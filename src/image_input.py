"""Validate public image uploads and rebuild them without original metadata."""

import base64
import re
import shutil
import subprocess
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_IMAGE_BODY = MAX_IMAGE_BYTES // 3 * 4 + 32768
MAX_PIXELS = 12_000_000
IMAGE_FORMATS = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}


PRIVATE_IMAGE_TEXT = re.compile(
    r"\b(?:aadhaar|admit\s+card|student\s+id|marksheet|statement\s+of\s+marks|grade\s+report|internship\s+certificate|certificate\s+of\s+(?:completion|participation)|certificate\s+is\s+awarded\s+to)\b|"
    r"\b(?:roll|registration)\s*(?:no\.?|number)\s*[:#-]?\s*[A-Z0-9-]*\d{3}",
    re.IGNORECASE,
)


def ocr_available() -> bool:
    return bool(shutil.which("tesseract"))


def local_text(image: bytes) -> str:
    try:
        return subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng"], input=image, capture_output=True,
            check=True, timeout=8,
        ).stdout.decode(errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("The local image privacy check is unavailable.") from exc


def prepare_image(content: str, content_type: str) -> tuple[dict, str]:
    if content_type not in IMAGE_FORMATS:
        raise ValueError("Choose a JPEG, PNG, or WebP image.")
    try:
        raw = base64.b64decode(content, validate=True)
        if not raw or len(raw) > MAX_IMAGE_BYTES:
            raise ValueError("Choose an image up to 3 MB.")
        with Image.open(BytesIO(raw), formats=(IMAGE_FORMATS[content_type],)) as original:
            if original.width * original.height > MAX_PIXELS:
                raise ValueError("Image resolution is too large. Crop it and try again.")
            if getattr(original, "n_frames", 1) != 1:
                raise ValueError("Choose a still image.")
            upright = ImageOps.exif_transpose(original)
            upright.thumbnail((2048, 2048))
            layer = upright.convert("RGBA")
            rgb = Image.new("RGB", layer.size, "white")
            rgb.paste(layer, mask=layer.getchannel("A"))
            output = BytesIO()
            rgb.save(output, "JPEG", quality=91, optimize=True)
    except (OSError, Image.DecompressionBombError, UnidentifiedImageError) as exc:
        raise ValueError("The image could not be read or does not match its format.") from exc
    text = local_text(output.getvalue())
    if PRIVATE_IMAGE_TEXT.search(text):
        raise ValueError("This looks like a private record. Upload a public notice or timetable instead.")
    return {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(output.getvalue()).decode("ascii")}}, text
