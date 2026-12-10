"""Pull fields out of OCR text lines with regex "templates", one per document type.

Every field comes back as {"value": ..., "confidence": 0-1, "source": "local" | "cloud"}.
A field we could not find has value None and confidence 0.
Dates become "YYYY-MM-DD"; income becomes a whole number of rupees (int).

Privacy: for Aadhaar we return ONLY name, dob and gender. The Aadhaar number is never
extracted or kept (the OCR lines already have it replaced by XXXX).
"""
import re
from datetime import date

from app.extract.doctype import ZERO_WIDTH, TAMIL, normalize

FIELDS = {
    "aadhaar": ["name", "dob", "gender"],
    "community": ["name", "parent_name", "community", "issue_date"],
    "income": ["name", "annual_income", "issue_date"],
    "marksheet": ["name", "dob"],
    "unknown": [],
}

_SEP = r"\s*[:;\-–.|]*\s*"  # OCR often reads ':' as ';' or '.'


# ---------- normalisers (dates, income, names) ----------

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def _iso(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat() if 1900 <= y <= 2100 else None
    except ValueError:
        return None


def parse_date(text: str) -> str | None:
    """'14/03/2005', '14-03-2005', '14.03.2005', '2005-03-14', '14 Mar 2005' -> '2005-03-14'.

    Indian documents write the day first, so '03/04/2005' is 3 April.
    """
    text = text.replace("O", "0").replace("o", "0") if re.search(r"\d", text) else text
    if m := re.search(r"(?<!\d)(\d{4})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?!\d)", text):
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    if m := re.search(r"(?<!\d)(\d{1,2})\s*[/\-.]\s*(\d{1,2})\s*[/\-.]\s*(\d{4})(?!\d)", text):
        return _iso(int(m[3]), int(m[2]), int(m[1]))
    if m := re.search(r"(?<!\d)(\d{1,2})[\s\-]*([a-z]{3,9})\.?[\s\-,]*(\d{4})(?!\d)", text.lower()):
        month = _MONTHS.get(m[2][:3])
        return _iso(int(m[3]), month, int(m[1])) if month else None
    return None


def parse_income(text: str) -> int | None:
    """'Rs. 1,20,000/-' -> 120000, '₹72,000' -> 72000, '1.5 lakh' -> 150000."""
    text = normalize(text).replace("₹", " rs ")
    if m := re.search(r"(\d+(?:\.\d+)?)\s*(?:lakhs?|lacs?|லட்சம்)", text):
        return round(float(m[1]) * 100_000)
    # A number made of digit groups with commas or spaces, e.g. "1,20,000" or "1, 20,000".
    if m := re.search(r"(?<![\d/])(\d{1,3}(?:\s?,\s?\d{2,3})+|\d+)(?:\.\d{1,2})?(?!\d)", text):
        value = int(re.sub(r"\D", "", m[1]))
        return value if value > 0 else None
    return None


def clean_name(text: str) -> str | None:
    """Keep letters (Latin + Tamil), spaces and dots; drop OCR junk. None if too short to be a name."""
    text = re.sub(rf"[^A-Za-z{TAMIL} .]", " ", text)  # also drops zero-width joiners
    text = re.sub(r"\s+", " ", text).strip(" .")
    letters = len(re.findall(rf"[A-Za-z{TAMIL}]", text))
    return text if letters >= 2 else None


# ---------- helpers ----------

def _field(value=None, confidence: float = 0.0, source: str = "local") -> dict:
    return {"value": value, "confidence": round(confidence if value is not None else 0.0, 2), "source": source}


def _find(lines, label: str, parse) -> dict:
    """Template step: find a line starting with `label`, parse the text after it.

    If the label is alone on its line, the value is read from the next line. A line whose value
    doesn't parse is skipped (e.g. the title "INCOME CERTIFICATE" also starts with "income").
    """
    rx = re.compile(rf"^\W*(?:{label}){_SEP}(.*)$", re.IGNORECASE)
    for i, line in enumerate(lines):
        m = rx.match(_clean(line.text))
        if not m:
            continue
        raw, conf = m[1].strip(), line.conf
        if not raw and i + 1 < len(lines):
            raw, conf = _clean(lines[i + 1].text), lines[i + 1].conf
        if raw and (value := parse(raw)) is not None:
            return _field(value, conf)
    return _field()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(ZERO_WIDTH)).strip()


# ---------- labels (English | Tamil) ----------

NAME = (r"name of the (?:candidate|student|applicant)|candidate'?s? name|(?:student|applicant)'?s? name|name"
        r"|தேர்வரின் பெயர்|மாணவரின் பெயர்|மாணவர் பெயர்|விண்ணப்பதாரர் பெயர்|பெயர்")
PARENT = (r"father\W{0,2}s?\s*name|mother\W{0,2}s?\s*name|parent\W{0,2}s?\s*name|guardian\W{0,2}s?\s*name"
          r"|தந்தையின் பெயர்|தந்தை பெயர்|தாயின் பெயர்|பெற்றோர் பெயர்|பாதுகாவலர் பெயர்")
ISSUE = r"date of issue|issue date|issued on|date of issuance|வழங்கிய தேதி|வழங்கப்பட்ட தேதி|வழங்கிய நாள்"
DOB = r"date of birth|d\.?o\.?b|birth date|பிறந்த தேதி|பிறந்த நாள்"
INCOME = r"annual income|total income|income|ஆண்டு வருமானம்|மொத்த வருமானம்|வருமானம்"

# Checked in this order: "Most Backward" must win before "Backward".
_COMMUNITY = [
    ("MBC", r"\bmbc\b|most backward|மிகவும் பிற்படுத்தப்பட்ட|மிகப் ?பிற்படுத்தப்பட்ட"),
    ("DNC", r"\bdnc\b|denotified|சீர்மரபினர்"),
    ("BC", r"\bbc\b|backward class|பிற்படுத்தப்பட்ட"),
    ("SC", r"\bsc\b|scheduled caste|ஆதிதிராவிடர்|பட்டியல் சாதி"),
    ("ST", r"\bst\b|scheduled tribe|பழங்குடியினர்"),
    ("OC", r"\boc\b|other communit|forward|முற்பட்ட"),
]
_GENDER = [  # "female" before "male"; Tamil ஆண் must not match inside ஆண்டு (year)
    ("female", rf"\bfemale\b|(?<![{TAMIL}])பெண்(?![{TAMIL}])"),
    ("male", rf"\bmale\b|(?<![{TAMIL}])ஆண்(?![{TAMIL}])"),
    # திருநர் is the word we use. A printed card may still use the older word, so the reader accepts it too
    # (the only place the old word is allowed: tests/test_browse.py checks every other file).
    ("transgender", r"\btransgender\b|திருநர்|திருநங்கை"),
]


def community_code(text: str) -> str | None:
    """'Most Backward Class (MBC)' / 'மிகவும் பிற்படுத்தப்பட்ட வகுப்பு' -> 'MBC'."""
    t = normalize(text)
    return next((code for code, rx in _COMMUNITY if re.search(rx, t)), None)


def _community(lines) -> dict:
    found = _find(lines, r"community category|community|category|வகுப்பு|சாதி", community_code)
    if found["value"] is None:  # no label: look anywhere on the page, but trust it less
        for line in lines:
            if code := community_code(line.text):
                return _field(code, line.conf * 0.8)
    return found


def _gender(lines) -> dict:
    for line in lines:
        t = normalize(line.text)
        for value, rx in _GENDER:
            if re.search(rx, t):
                return _field(value, line.conf)
    return _field()


def _aadhaar_name(lines) -> dict:
    """Aadhaar cards have no "Name:" label. The English name is the Latin-only line just above the DOB."""
    for i, line in enumerate(lines):
        if re.search(DOB + r"|year of birth|\d{2}/\d{2}/\d{4}", normalize(line.text)):
            for prev in reversed(lines[:i]):
                text = _clean(prev.text)
                if re.search(rf"government|india|aadhaa?r|[{TAMIL}]", text, re.IGNORECASE):
                    continue
                if name := clean_name(text):
                    return _field(name, prev.conf)
            break
    return _field()


def _aadhaar_dob(lines) -> dict:
    for line in lines:
        t = normalize(line.text)
        if re.search(DOB + r"|year of birth|பிறந்த", t) and (d := parse_date(t)):
            return _field(d, line.conf)
    for line in lines:  # fallback: the first date on the card
        if d := parse_date(line.text):
            return _field(d, line.conf * 0.8)
    return _field()


# ---------- main entry ----------

def extract_fields(doc_type: str, lines, source: str = "local") -> dict[str, dict]:
    """lines: OcrLine-like objects (.text, .conf 0-1). Returns {field: {value, confidence, source}}."""
    if doc_type == "aadhaar":
        out = {"name": _aadhaar_name(lines), "dob": _aadhaar_dob(lines), "gender": _gender(lines)}
    elif doc_type == "community":
        out = {"name": _find(lines, NAME, clean_name), "parent_name": _find(lines, PARENT, clean_name),
               "community": _community(lines), "issue_date": _find(lines, ISSUE, parse_date)}
    elif doc_type == "income":
        out = {"name": _find(lines, NAME, clean_name), "annual_income": _find(lines, INCOME, parse_income),
               "issue_date": _find(lines, ISSUE, parse_date)}
    elif doc_type == "marksheet":
        out = {"name": _find(lines, NAME, clean_name), "dob": _find(lines, DOB, parse_date)}
    else:
        out = {}
    for f in out.values():
        f["source"] = source
    return out


def overall_confidence(fields: dict[str, dict]) -> float:
    """Average field confidence; a missing field counts as 0. No fields -> 0."""
    return sum(f["confidence"] for f in fields.values()) / len(fields) if fields else 0.0
