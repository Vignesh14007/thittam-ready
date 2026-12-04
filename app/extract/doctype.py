"""Guess the document type from its OCR text, using English and Tamil keywords.

Each keyword has a weight: a title like "Income Certificate" counts 3, a label like
"Annual Income" counts 2, a loose word counts 1. The type with the highest score wins.
If nothing scores at least 2, we say "unknown" instead of guessing.
"""
import re
import unicodedata

DOC_TYPES = ("aadhaar", "community", "income", "marksheet")
MIN_SCORE = 2

TAMIL = f"{chr(0x0B80)}-{chr(0x0BFF)}"  # Tamil Unicode block, for use inside [...] in regexes
ZERO_WIDTH = {0x200C: None, 0x200D: None}  # Tesseract adds these after Tamil letters; drop them

# (regex, weight). Text is lower-cased and NFC-normalised first; Tamil spaces are optional.
_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "aadhaar": [
        (r"aadhaa?r", 3), (r"ஆதார்", 3), (r"unique identification", 3), (r"\buidai\b", 3),
        (r"government of india", 2), (r"இந்திய அரசாங்கம்", 2), (r"\bvid\b", 1),
        (r"\b(?:male|female)\b", 1), (r"\bdob\b|year of birth", 1),
    ],
    "community": [
        (r"community certificate|caste certificate", 3), (r"சாதி ?ச் ?சான்றிதழ்|சமூகச் ?சான்றிதழ்", 3),
        (r"community category|\bcommunity\b", 2), (r"backward class|scheduled (?:caste|tribe)|denotified", 1),
        (r"வகுப்பு ?:|பிற்படுத்தப்பட்ட|ஆதிதிராவிடர்|பழங்குடியினர்|சீர்மரபினர்", 1),
    ],
    "income": [
        (r"income certificate", 3), (r"வருமானச் ?சான்றிதழ்", 3),
        (r"annual income", 2), (r"ஆண்டு வருமானம்", 2), (r"\bincome\b|வருமானம்", 1),
    ],
    "marksheet": [
        (r"mark ?sheet|mark statement|statement of marks", 3), (r"மதிப்பெண்", 3),
        (r"\bsslc\b|secondary school leaving|government examinations|அரசுத் ?தேர்வு", 2),
        (r"name of the candidate|தேர்வரின் பெயர்|register no|பதிவு எண்", 1), (r"\btotal\b|மொத்தம்", 1),
    ],
}
_COMPILED = {t: [(re.compile(p), w) for p, w in kws] for t, kws in _KEYWORDS.items()}


def normalize(text: str) -> str:
    """NFC + lower case, drop zero-width joiners Tesseract adds after Tamil letters, squeeze spaces."""
    text = unicodedata.normalize("NFC", text).translate(ZERO_WIDTH)
    return re.sub(r"[ \t]+", " ", text).lower()


def scores(text: str) -> dict[str, int]:
    text = normalize(text)
    return {t: sum(w for rx, w in kws if rx.search(text)) for t, kws in _COMPILED.items()}


def detect_doc_type(text: str) -> str:
    """'aadhaar' | 'community' | 'income' | 'marksheet' | 'unknown'."""
    s = scores(text)
    best = max(s, key=s.get)  # on a tie "aadhaar" wins (listed first): fail closed, never sent to cloud
    return best if s[best] >= MIN_SCORE else "unknown"
