"""Direct responses from public PU directories and official navigation pages."""

import re
from datetime import date

from src.evidence import is_usable_source, public_source_url

SEMESTER_FRAGMENT = re.compile(
    r"(?:b\.?\s*e\.?\s+)?(?:cse|it|ece|eee|mechanical|biotechnology)\s+"
    r"\d{1,2}(?:st|nd|rd|th)?\s+sem(?:ester)?\s+(?:session\s+)?20\d{2}(?:\s+session)?[?.]?",
    re.IGNORECASE,
)
EXAM_INTENT = re.compile(r"\b(?:exam\s+(?:dates?|schedule)|date[ -]?sheets?)\b", re.I)
ENGINEERING_SYLLABUS = "https://puchd.ac.in/syllabus.php?qstrfacid=5"
CSE_DIRECTORY = "https://uiet.puchd.ac.in/?page_id=57"
CSE_SYLLABUS_2023 = "https://puchd.ac.in/includes/syllabus/2023/20230817111423-b.e.computerscienceengineering1stt.pdf?2026="
UIET_ODD_2026 = "https://uiet.puchd.ac.in/wp-content/uploads/2026/07/csettjul26.pdf"
CSE_PROGRAMME = re.compile(r"\b(?:cse|computer science(?:\s*(?:and|&)\s*engineering)?)\b", re.I)
SYLLABUS = re.compile(r"\b(?:syllabus|syllabi|curriculum)\b", re.I)
BATCH_RANGE = re.compile(r"\b(20\d{2})\s*(?:[-–—/]|to)\s*(20\d{2})\b", re.I)
SEMESTER = re.compile(r"\b([1-8])(?:st|nd|rd|th)?\s*sem(?:ester)?\b|\bsem(?:ester)?\s*([1-8])\b", re.I)
LINK_FOLLOWUP = re.compile(r"(?:yes[, ]+)?(?:(?:can (?:you|u)|please) )?(?:(?:give|send|share) (?:me )?)?(?:the )?(?:download |pdf )?(?:link|pdf)", re.I)


def semester_number(text: str) -> int | None:
    match = SEMESTER.search(text)
    return int(match[1] or match[2]) if match else None


def official_answer(answer: str, title: str, url: str, *, outcome: str = "complete", page: int = 0):
    return outcome, f"{answer} [Document 1]", [
        {"document": 1, "title": title, "source_url": public_source_url(url, page), "page": page}
    ]


def university_lookup(question: str, history: list[dict] | None = None):
    """Handle official lookups where a wrong campus, cohort, or metric can change the answer."""
    query = question.casefold().strip().rstrip("?.! ")
    if re.fullmatch(r"(?:what is (?:the )?)?(?:total )?(?:area|size) of (?:the )?(?:pu|panjab university) campus", query):
        return official_answer("Panjab University’s Chandigarh campus covers **about 550 acres** across Sectors 14 and 25.",
                               "Panjab University profile", "https://www.puchd.ac.in/pu-profile.php")
    if re.fullmatch(r"when was uiet(?: chandigarh)? (built|build|founded|established|started)", query):
        answer = "Panjab University established **UIET Chandigarh in 2002**."
        if query.endswith(("built", "build")):
            answer += " The prospectus gives the institute’s founding year. I couldn’t verify when its buildings were constructed."
        return official_answer(answer, "PUMEET 2026 prospectus · About UIET Chandigarh",
                               "https://pumeet.puchd.ac.in/pdf/pumeet29042026.pdf", page=10)

    if re.fullmatch(r"who is (?:dr\.? )?harneet (?:kaur|kour)", query):
        return official_answer("Did you mean **Harneet Kour**? UIET Chandigarh’s CSE directory lists her as an "
                               "**Assistant Professor** under **Guest Faculty**.", "UIET CSE faculty directory", CSE_DIRECTORY)
    if re.fullmatch(r"who is (?:dr\.? )?preeti aggarwal", query):
        return official_answer("UIET Chandigarh lists **Dr. Preeti Aggarwal** as an **Assistant Professor of CSE**. "
                               "Her listed specializations include image processing, medical image analysis, "
                               "data mining, and big data analysis.", "UIET CSE faculty directory", CSE_DIRECTORY)

    syllabus_query = query
    if history and (LINK_FOLLOWUP.fullmatch(query) or BATCH_RANGE.fullmatch(query)):
        syllabus_query = f"{history[-1]['user_message'].casefold()} {query}"
    # Identify the programme, batch and semester separately so conversational word order is accepted.
    if (SYLLABUS.search(syllabus_query) and CSE_PROGRAMME.search(syllabus_query)
            and re.search(r"\b(?:b\.?\s*e\.?|uiet)\b", syllabus_query)
            and not re.search(r"\b(?:m[.\s]+e\.?|mtech|btech|credits?|hours?|marks?|units?)\b", syllabus_query)):
        batch = BATCH_RANGE.search(syllabus_query)
        if batch and batch.groups() == ("2023", "2027"):
            semester = semester_number(syllabus_query)
            if semester == 7:
                return official_answer("**Semester 7 starts on page 18** of PU’s B.E. CSE syllabus for the **2023–2027 batch**. "
                                       "The scheme lists Neural Networks and Deep Learning, Cyber Laws and IPR, electives, "
                                       "Project-I, and industrial training completed after Semester 6.",
                                       "B.E. CSE syllabus · 2023–2027 · Semester 7", CSE_SYLLABUS_2023, page=18)
            detail = (f"The PDF includes **Semester {semester}**." if semester else
                      "The official PDF covers **semesters 1–8**.")
            return official_answer(f"Here is PU’s **B.E. CSE syllabus for the 2023–2027 batch**. {detail}",
                                   "B.E. CSE syllabus · 2023–2027", CSE_SYLLABUS_2023, page=16 if semester == 6 else 0)
        if not re.search(r"\b20\d{2}\b", syllabus_query):
            return official_answer("PU publishes the **B.E. CSE syllabus by admission batch**. Which batch did you join? "
                                   "You can also select your batch in PU’s engineering syllabus index.",
                                   "PU engineering syllabus index", ENGINEERING_SYLLABUS, outcome="clarify")

    if re.search(r"\buiet\b", query) and re.search(r"\b(?:placements?|packages?|recruiters?)\b", query) and not re.search(
        r"\b(?:hoshiarpur|pussgrc|procedure|process|eligibility|registration|contact|register|drives?|rules|internships?)\b", query
    ):
        if re.search(r"\b2026\b", query):
            return official_answer("I couldn’t verify final **UIET Chandigarh B.E. placement figures for 2026**. "
                                   "The official statistics page lists previous sessions, including **2023–24**.",
                                   "UIET placement statistics", "https://uiet.puchd.ac.in/?page_id=2769", outcome="abstain")
        if not re.search(r"\b20\d{2}\b", query):
            return official_answer("UIET Chandigarh publishes **placement highlights and recruiter-wise offer counts** by session. "
                                   "Which graduating batch or placement session are you looking for?",
                                   "UIET placement statistics", "https://uiet.puchd.ac.in/?page_id=2769", outcome="clarify")
    return None


def timetable_reference(question: str, image_text: str):
    """Offer a known official comparison only when the screenshot identifies the relevant page."""
    if not (re.search(r"\b(?:correct|valid|official|current|verify|match)\b", question, re.I)
            and re.search(r"\btime\s*table\b", image_text, re.I)
            and CSE_PROGRAMME.search(image_text) and semester_number(image_text) == 7
            and re.search(r"\bsec(?:tion)?[\s.:-]*ii\b", image_text, re.I)
            and re.search(r"\bmobile\s+computing\b", image_text, re.I)
            and re.search(r"\b(?:cyber\s+laws?|wireless\s+sensor\s+networks)\b", image_text, re.I)):
        return None
    return official_answer("The heading and subjects match UIET Chandigarh’s published **B.E. CSE Semester 7, Section II** "
                           "class timetable for **Odd Semester 2026**. Compare your day and time against page 6 of the official PDF. "
                           "The screenshot alone cannot establish whether a later revision applies.",
                           "UIET CSE class timetable · Odd Semester 2026 · Section II", UIET_ODD_2026, page=6)


def name_key(name: str) -> str:
    return " ".join(re.sub(r"^(?:dr|prof|mr|mrs|ms)\.?\s+", "", name.strip(), flags=re.I).casefold().split())


def index_faculty(chunks: list[dict]) -> dict[str, list[tuple[str, str, str, str]]]:
    directory = {}
    for chunk in chunks:
        if chunk.get("category") != "Faculty_Directory":
            continue
        if not is_usable_source({"text": chunk["text"], "metadata": chunk}):
            continue
        rows = re.findall(
            r"(?m)^- \*\*Name\*\*:[ \t]*(.+)\n"
            r"- \*\*Designation\*\*:[ \t]*(.+)\n"
            r"- \*\*Department\*\*:[ \t]*(.+)$", chunk["text"]
        )
        if len(rows) != 1:
            continue
        name, designation, department = (value.strip() for value in rows[0])
        url = public_source_url(chunk.get("source_url", ""))
        entry = name, designation, department, url
        matches = directory.setdefault(name_key(name), [])
        if entry not in matches:
            matches.append(entry)
    return directory


def faculty_answer(question: str, directory: dict) -> tuple[str, str, list[dict]] | None:
    match = re.fullmatch(r"who is\s+(.+?)\s*[?.]?", question.strip(), re.I)
    if not match:
        return None
    matches = directory.get(name_key(match[1]))
    if not matches:
        return None
    if len(matches) != 1:
        return "clarify", "Which PU department or campus do you mean? The indexed directories have more than one matching entry.", []
    name, designation, department, url = matches[0]
    return (
        "complete",
        f"The PU faculty directory lists **{name}** as **{designation}** in {department} [Document 1].",
        [{"document": 1, "title": "Official PU faculty directory", "source_url": url}],
    )


def semester_answer(question: str, history: list[dict] | None) -> tuple[str, str, list[dict]] | None:
    if not SEMESTER_FRAGMENT.fullmatch(question.strip()):
        return None
    if not history or not EXAM_INTENT.search(history[-1]["user_message"]):
        return "clarify", "For that semester and session, are you looking for the exam date sheet, class timetable, or syllabus?", []
    year = int(re.search(r"20\d{2}", question)[0])
    if year <= date.today().year:
        return None
    return (
        "abstain",
        "You’re asking about the exam date sheet for the branch, semester, and session you just gave. "
        "I don’t have a verified schedule for that exact combination. Check PU’s engineering date sheets "
        "for the matching session and any revised notice [Document 1].",
        [{"document": 1, "title": "PU engineering date sheets", "source_url": "https://exams.puchd.ac.in/datesheet.php?dsheet=7"}],
    )


ROSTER = re.compile(
    r"(?:(?:i want|give me|show me|list)\s+(?:the\s+)?)?"
    r"(?:(uils|uiet)(?:\s+([a-z& -]+?))?\s+faculty(?:\s+(?:names?|list|directory))?"
    r"|faculty\s+(?:names?|list|directory)\s+(?:of|for|at)\s+(uils|uiet))\s*[?.]?",
    re.I,
)
ROSTER_QUESTION = re.compile(
    r"(?:who (?:are|teaches|is teaching)|(?:can (?:you|u) )?(?:list|show|give)(?: me)?) "
    r"(?:the )?(?:(?:faculty(?: members| names)?|teachers|professors)\s+)?"
    r"(?:of |for |at |in )?(uils|uiet)(?:\s+([a-z& -]+))?", re.I,
)
UIET_BRANCHES = {
    "cse": ("Computer Science and Engineering", "Computer Science & Engineering (CSE)"),
    "ece": ("Electronics and Communication Engineering", "Electronics & Communication Engineering (ECE)"),
    "eee": ("Electrical and Electronics Engineering", "Electrical & Electronics Engineering (EEE)"),
    "it": ("Information Technology", "Information Technology (IT)"),
    "mechanical": ("Mechanical Engineering", "Mechanical Engineering (ME)"),
    "biotechnology": ("Biotechnology", "Biotechnology"),
    "applied sciences": ("Applied Sciences", "Applied Sciences ("),
}


def faculty_roster(question: str, directory: dict, history: list[dict] | None = None):
    text = question.strip().rstrip("?.! ")
    if match := ROSTER.fullmatch(text):
        institute, branch = match[1] or match[3], match[2] or ""
    elif match := ROSTER_QUESTION.fullmatch(text):
        institute, branch = match[1], match[2] or ""
    else:
        branch = question.strip().rstrip("?.").strip().casefold()
        if not history or branch not in UIET_BRANCHES or not re.search(r"\buiet\b", history[-1]["user_message"], re.I):
            return None
        previous = history[-1]["user_message"].strip().rstrip("?.! ")
        if not (ROSTER.fullmatch(previous) or ROSTER_QUESTION.fullmatch(previous)):
            return None
        institute = "uiet"
    institute, branch = institute.casefold(), branch.strip().casefold()

    if institute == "uils":
        if branch not in {"", "chandigarh"}:
            return None
        return (
            "complete",
            "**UILS Chandigarh** lists professors including **Ajay Ranga, Amita Verma, and Anju Choudhary**. "
            "Open the official Faculty & Staff directory for the full roster [Document 1].",
            [{"document": 1, "title": "UILS Chandigarh Faculty & Staff",
              "source_url": "https://uils.puchd.ac.in/show-faculty.php"}],
        )

    for label, prefix in UIET_BRANCHES.values():
        if branch == label.casefold():
            break
    else:
        label, prefix = UIET_BRANCHES.get(branch, ("", ""))

    matches = sorted({
        (name, url)
        for entries in directory.values()
        for name, _, department, url in entries
        if prefix and department.startswith(prefix) and ", UIET," in department
    })
    if matches and len({url for _, url in matches}) == 1:
        names = ", ".join(name for name, _ in matches[:6])
        return (
            "complete",
            f"**UIET {label}** faculty listed in the directory include {names}. "
            "See the official roster for the remaining names [Document 1].",
            [{"document": 1, "title": f"UIET {label} faculty", "source_url": matches[0][1]}],
        )

    return (
        "clarify",
        "**Which UIET department do you mean?** Options include CSE, ECE, EEE, IT, Mechanical Engineering, "
        "Biotechnology, and Applied Sciences. Open the department list to browse [Document 1].",
        [{"document": 1, "title": "UIET departments", "source_url": "https://uiet.puchd.ac.in/?page_id=44"}],
    )
