import base64
from io import BytesIO

import httpx
from fastapi.testclient import TestClient
from PIL import Image, PngImagePlugin

from src import image_input, pilot, server


def image_fixture() -> str:
    buffer = BytesIO()
    with Image.new("RGB", (32, 18), "white") as image:
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "metadata sent only to test removal")
        image.save(buffer, format="PNG", pnginfo=metadata)
    return base64.b64encode(buffer.getvalue()).decode()


def test_image_normalized_and_metadata_removed(monkeypatch):
    monkeypatch.setattr(image_input, "local_text", lambda _: "Public examination timetable")
    picture, text = image_input.prepare_image(image_fixture(), "image/png")
    result = picture["inlineData"]
    assert text == "Public examination timetable"
    assert result["mimeType"] == "image/jpeg"
    with Image.open(BytesIO(base64.b64decode(result["data"]))) as image:
        assert image.size == (32, 18)
        assert "Comment" not in image.info


def test_signed_image_chat_blocks_private_and_preserves_history(monkeypatch, tmp_path):
    for key, value in {
        "PU_PILOT_MODE": "1",
        "PU_ENABLE_IMAGE_UPLOADS": "1",
        "PU_PILOT_ACCOUNT_PER_MINUTE": "10",
        "PU_QUOTA_DB": str(tmp_path / "quota.sqlite3"),
        "SUPABASE_URL": "https://supabase.test",
        "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_example",
        "GEMINI_API_KEY": "test-key",
    }.items():
        monkeypatch.setenv(key, value)

    base_client = httpx.AsyncClient
    calls = []
    user_id = "test-user"

    def authenticate(request):
        assert request.url.path == "/auth/v1/user"
        return httpx.Response(200, json={"id": user_id})

    monkeypatch.setattr(
        pilot.httpx, "AsyncClient",
        lambda **kw: base_client(transport=httpx.MockTransport(authenticate), **kw),
    )
    monkeypatch.setattr(server, "ocr_available", lambda: True)
    monkeypatch.setattr(server.retriever, "retrieve", lambda **kw: (_ for _ in ()).throw(AssertionError("Image used RAG")))
    monkeypatch.setattr(server.gemini, "generate_answer",
                        lambda payload, model, key: calls.append(payload) or "The public notice shows a timetable.")
    payload = {"message": "What does this notice show?", "content_type": "image/png",
               "data": image_fixture(), "public": True}
    client = TestClient(server.app, client=("image-test", 50000))
    headers = {"Authorization": "Bearer test"}
    assert client.post("/api/chat/image", json=payload).status_code == 401
    assert client.post("/api/chat/image", headers=headers, json={**payload, "public": False}).status_code == 400

    monkeypatch.setattr(image_input, "local_text", lambda _: "Student ID and personal record")
    assert client.post("/api/chat/image", headers=headers, json=payload).status_code == 400
    monkeypatch.setattr(image_input, "local_text", lambda _: "INTERNSHIP\nCERTIFICATE")
    private = client.post("/api/chat/image", headers=headers, json=payload)
    assert private.status_code == 400
    assert "private record" in private.json()["detail"]
    assert calls == []
    monkeypatch.setattr(image_input, "local_text", lambda _: "Public examination notice")
    response = client.post("/api/chat/image", headers=headers, json=payload)
    assert response.status_code == 200
    assert response.json()["saved"] is False
    assert response.json()["citations"] == []
    assert response.headers["cache-control"] == "no-store"
    assert calls[0]["contents"][0]["parts"][1]["inlineData"]["mimeType"] == "image/jpeg"

    monkeypatch.setenv("GEMINI_MODEL", "test-primary")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "test-fallback")
    attempted = []

    def unavailable(payload, model, key):
        attempted.append(model)
        request = httpx.Request("POST", "https://provider.test/")
        raise httpx.HTTPStatusError("unavailable", request=request, response=httpx.Response(503))

    monkeypatch.setattr(server.gemini, "generate_answer", unavailable)
    outage = client.post("/api/chat/image", headers=headers, json=payload)
    assert outage.status_code == 503
    assert "temporarily unavailable" in outage.json()["detail"]
    assert attempted == ["test-primary", "test-fallback"]

    monkeypatch.setattr(server.gemini, "generate_answer", lambda *args: "")
    unreadable = client.post("/api/chat/image", headers=headers, json=payload)
    assert unreadable.status_code == 422
    assert "clear crop" in unreadable.json()["detail"]

    rule = "The public admission notice requires a valid diploma."
    monkeypatch.setattr(server.retriever, "retrieve", lambda **kw: [{
        "text": rule, "metadata": {"source_url": "https://admissions.puchd.ac.in/notice.pdf", "page": 3},
    }])
    monkeypatch.setattr(server.gemini, "generate_answer", lambda *args: (
        'The official notice requires a valid diploma [Document 1].\n'
        'PU_EVIDENCE: {"status":"answered","sources":[{"document":1,"quote":"' + rule + '"}]}'
    ))
    grounded = client.post("/api/chat/image", headers=headers, json={
        **payload, "message": "What does PU require for admission?",
    })
    assert grounded.status_code == 200
    assert grounded.json()["citations"][0]["source_url"] == "https://admissions.puchd.ac.in/notice.pdf#page=3"
    assert "PU_EVIDENCE" not in grounded.json()["answer"]

    user_id = "timetable-test-user"
    monkeypatch.setattr(image_input, "local_text", lambda _: (
        "Timetable For BE Computer Science (Sec-II) (7th Semester) Mobile Computing Cyber Laws and IPR"
    ))
    reference = client.post("/api/chat/image", headers=headers, json={
        **payload, "message": "is this the correct uiet timetable?",
    })
    assert reference.status_code == 200
    assert reference.json()["model"] == "reviewed-pu-source"
    assert reference.json()["citations"][0]["source_url"].endswith("csettjul26.pdf#page=6")
