"""Make FAKE Tamil Nadu-style documents for testing. All people, numbers and details are made up.

Run from the project root:  python eval/generate_fakes.py   (or: python -m eval.generate_fakes)
Writes eval/test_cases/*.jpg + answers.json (the correct value of every field).

Each fake person gets 4 documents: Aadhaar card, community certificate, income certificate and
SSLC marksheet. Some are in English, some in Tamil, and some are slightly rotated or blurred,
like real phone photos. Every image says "FAKE SPECIMEN" so nobody mistakes it for a real one.
"""
import sys
from pathlib import Path

# Let `python eval/<script>.py` find the `app` and `eval` packages: add the project root to the path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import random
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.extract.doctype import TAMIL as TAMIL_CHARS
from app.privacy.aadhaar_mask import verhoeff_check_digit

OUT_DIR = Path(__file__).parent / "test_cases"
FONT_DIR = Path("/usr/share/fonts/google-noto")
LATIN = FONT_DIR / "NotoSans-Regular.ttf"
LATIN_BOLD = FONT_DIR / "NotoSans-Bold.ttf"
TAMIL = FONT_DIR / "NotoSansTamil-Regular.ttf"
TAMIL_BOLD = FONT_DIR / "NotoSansTamil-Bold.ttf"

# Fake people. Names are common, made-up combinations; no real person is meant.
PEOPLE = [
    dict(name="ARUN KUMAR S", name_ta="அருண் குமார்", father="SELVAM K", father_ta="செல்வம்",
         gender="male", dob="2005-03-14", community="MBC", income=96000),
    dict(name="PRIYA DHARSHINI R", name_ta="பிரியா தர்ஷினி", father="RAJENDRAN M", father_ta="ராஜேந்திரன்",
         gender="female", dob="2004-11-02", community="BC", income=150000),
    dict(name="KAVIN RAJ M", name_ta="கவின் ராஜ்", father="MURUGAN P", father_ta="முருகன்",
         gender="male", dob="2006-07-21", community="SC", income=72000),
    dict(name="DIVYA BHARATHI K", name_ta="திவ்யா பாரதி", father="KANNAN V", father_ta="கண்ணன்",
         gender="female", dob="2005-01-09", community="DNC", income=210000),
    dict(name="SURYA PRAKASH T", name_ta="சூர்யா பிரகாஷ்", father="THANGARAJ A", father_ta="தங்கராஜ்",
         gender="male", dob="2004-09-30", community="ST", income=60000),
    dict(name="MEENA KUMARI L", name_ta="மீனா குமாரி", father="LOGANATHAN S", father_ta="லோகநாதன்",
         gender="female", dob="2006-12-18", community="OC", income=180000),
]

COMMUNITY_EN = {"BC": "Backward Class (BC)", "MBC": "Most Backward Class (MBC)",
                "DNC": "Denotified Community (DNC)", "SC": "Scheduled Caste (SC)",
                "ST": "Scheduled Tribe (ST)", "OC": "Other Community (OC)"}
COMMUNITY_TA = {"BC": "பிற்படுத்தப்பட்ட வகுப்பு", "MBC": "மிகவும் பிற்படுத்தப்பட்ட வகுப்பு",
                "DNC": "சீர்மரபினர்", "SC": "ஆதிதிராவிடர்", "ST": "பழங்குடியினர்", "OC": "முற்பட்ட வகுப்பு"}
GENDER = {"male": ("ஆண்", "MALE"), "female": ("பெண்", "FEMALE")}
VARIANTS = ["clean", "rotated", "clean", "blurred"]

_TAMIL_RUN = re.compile(rf"([{TAMIL_CHARS}]+(?:[ {TAMIL_CHARS}]*[{TAMIL_CHARS}])?)")  # a run of Tamil text


def _font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.RAQM)


def _draw(draw: ImageDraw.ImageDraw, xy, text: str, size: int = 30, bold: bool = False, fill="black"):
    """Draw a line that may mix Tamil and Latin: each run uses the font that has its letters."""
    x, y = xy
    for part in _TAMIL_RUN.split(text):
        if not part:
            continue
        is_tamil = bool(_TAMIL_RUN.fullmatch(part))
        font = _font((TAMIL_BOLD if bold else TAMIL) if is_tamil else (LATIN_BOLD if bold else LATIN), size)
        draw.text((x, y), part, font=font, fill=fill)
        x += draw.textlength(part, font=font)


def _dmy(iso: str, sep: str = "/") -> str:
    y, m, d = iso.split("-")
    return f"{d}{sep}{m}{sep}{y}"


def _rupees(n: int) -> str:
    """Indian grouping: 120000 -> '1,20,000'."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([head, *groups, tail]) if head else ",".join([*groups, tail])


def _fake_aadhaar(rnd: random.Random) -> str:
    base = str(rnd.randint(2, 9)) + "".join(str(rnd.randint(0, 9)) for _ in range(10))
    return base + verhoeff_check_digit(base)


def _page(size=(1400, 1000)):
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, size[0] - 20, size[1] - 20], outline="#555555", width=3)
    return img, draw


def _stamp(draw, size):
    _draw(draw, (size[0] - 520, size[1] - 70), "FAKE SPECIMEN - FOR TESTING ONLY", 24, fill="#b00000")


# ---------- the four document types ----------

def aadhaar(p: dict, rnd: random.Random, lang: str) -> tuple[Image.Image, dict]:
    """Aadhaar cards are always bilingual (Tamil + English), like real TN cards."""
    size = (1300, 820)
    img, draw = _page(size)
    _draw(draw, (380, 50), "இந்திய அரசாங்கம்", 34, bold=True)
    _draw(draw, (380, 100), "Government of India", 34, bold=True)
    draw.rectangle([60, 190, 300, 480], fill="#d9d9d9", outline="#888888")  # photo placeholder
    gta, gen = GENDER[p["gender"]]
    _draw(draw, (360, 200), p["name_ta"], 36)
    _draw(draw, (360, 260), p["name"], 36)
    _draw(draw, (360, 330), f"பிறந்த நாள்/DOB: {_dmy(p['dob'])}", 34)
    _draw(draw, (360, 400), f"{gta} / {gen}", 34)
    n = _fake_aadhaar(rnd)
    _draw(draw, (380, 560), f"{n[:4]} {n[4:8]} {n[8:]}", 56, bold=True)
    _draw(draw, (330, 670), "ஆதார் - சாதாரண மனிதனின் அதிகாரம்", 30, fill="#b00000")
    _stamp(draw, size)
    return img, {"name": p["name"], "dob": p["dob"], "gender": p["gender"]}


def community(p: dict, rnd: random.Random, lang: str) -> tuple[Image.Image, dict]:
    size = (1400, 1000)
    img, draw = _page(size)
    no = f"CC/{rnd.randint(2023, 2025)}/{rnd.randint(1000, 99999):05d}"
    issued = f"2025-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}"
    if lang == "en":
        name, father = p["name"], p["father"]
        lines = [
            ("GOVERNMENT OF TAMIL NADU", 40, True),
            ("REVENUE DEPARTMENT", 32, True),
            ("COMMUNITY CERTIFICATE", 40, True),
            (f"Certificate No: {no}", 30, False),
            (f"Name: {name}", 32, False),
            (f"Father's Name: {father}", 32, False),
            ("Village: Perundurai, Taluk: Perundurai, District: Erode", 28, False),
            (f"Community Category: {COMMUNITY_EN[p['community']]}", 32, False),
            (f"Date of Issue: {_dmy(issued)}", 32, False),
            ("Tahsildar, Perundurai", 28, False),
        ]
    else:
        name, father = p["name_ta"], p["father_ta"]
        lines = [
            ("தமிழ்நாடு அரசு", 40, True),
            ("வருவாய்த் துறை", 32, True),
            ("சாதிச் சான்றிதழ்", 40, True),
            (f"சான்றிதழ் எண்: {no}", 30, False),
            (f"பெயர்: {name}", 32, False),
            (f"தந்தையின் பெயர்: {father}", 32, False),
            ("வட்டம்: பெருந்துறை, மாவட்டம்: ஈரோடு", 28, False),
            (f"வகுப்பு: {COMMUNITY_TA[p['community']]}", 32, False),
            (f"வழங்கிய தேதி: {_dmy(issued)}", 32, False),
            ("வட்டாட்சியர், பெருந்துறை", 28, False),
        ]
    _lay_out(draw, lines)
    _stamp(draw, size)
    return img, {"name": name, "parent_name": father, "community": p["community"], "issue_date": issued}


def income(p: dict, rnd: random.Random, lang: str) -> tuple[Image.Image, dict]:
    size = (1400, 1000)
    img, draw = _page(size)
    no = f"IC/2025/{rnd.randint(1000, 99999):05d}"
    issued = f"2025-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}"
    if lang == "en":
        name = p["name"]
        lines = [
            ("GOVERNMENT OF TAMIL NADU", 40, True),
            ("REVENUE DEPARTMENT", 32, True),
            ("INCOME CERTIFICATE", 40, True),
            (f"Certificate No: {no}", 30, False),
            (f"Name: {name}", 32, False),
            (f"Father's Name: {p['father']}", 32, False),
            (f"Annual Income: Rs. {_rupees(p['income'])}/-", 32, False),
            (f"Date of Issue: {_dmy(issued, '-')}", 32, False),
            ("Tahsildar, Perundurai", 28, False),
        ]
    else:
        name = p["name_ta"]
        lines = [
            ("தமிழ்நாடு அரசு", 40, True),
            ("வருவாய்த் துறை", 32, True),
            ("வருமானச் சான்றிதழ்", 40, True),
            (f"சான்றிதழ் எண்: {no}", 30, False),
            (f"பெயர்: {name}", 32, False),
            (f"தந்தையின் பெயர்: {p['father_ta']}", 32, False),
            (f"ஆண்டு வருமானம்: ரூ. {_rupees(p['income'])}/-", 32, False),
            (f"வழங்கிய தேதி: {_dmy(issued, '-')}", 32, False),
            ("வட்டாட்சியர், பெருந்துறை", 28, False),
        ]
    _lay_out(draw, lines)
    _stamp(draw, size)
    return img, {"name": name, "annual_income": p["income"], "issue_date": issued}


def marksheet(p: dict, rnd: random.Random, lang: str) -> tuple[Image.Image, dict]:
    size = (1400, 1100)
    img, draw = _page(size)
    reg = str(rnd.randint(1000000, 9999999))  # 7 digits, like a register number
    marks = [rnd.randint(55, 99) for _ in range(5)]
    if lang == "en":
        name = p["name"]
        subjects = ["Tamil", "English", "Mathematics", "Science", "Social Science"]
        lines = [
            ("GOVERNMENT OF TAMIL NADU", 38, True),
            ("DEPARTMENT OF GOVERNMENT EXAMINATIONS", 32, True),
            ("SSLC MARK STATEMENT", 38, True),
            (f"Name of the Candidate: {name}", 32, False),
            (f"Date of Birth: {_dmy(p['dob'], '-')}", 32, False),
            (f"Register No: {reg}", 30, False),
        ]
        total = "Total"
    else:
        name = p["name_ta"]
        subjects = ["தமிழ்", "ஆங்கிலம்", "கணிதம்", "அறிவியல்", "சமூக அறிவியல்"]
        lines = [
            ("தமிழ்நாடு அரசு", 38, True),
            ("அரசுத் தேர்வுகள் இயக்ககம்", 32, True),
            ("பத்தாம் வகுப்பு மதிப்பெண் சான்றிதழ்", 38, True),
            (f"தேர்வரின் பெயர்: {name}", 32, False),
            (f"பிறந்த தேதி: {_dmy(p['dob'], '-')}", 32, False),
            (f"பதிவு எண்: {reg}", 30, False),
        ]
        total = "மொத்தம்"
    lines += [(f"{s}: {m:03d}", 28, False) for s, m in zip(subjects, marks)]
    lines.append((f"{total}: {sum(marks):03d}", 30, True))
    _lay_out(draw, lines, gap=68)
    _stamp(draw, size)
    return img, {"name": name, "dob": p["dob"]}


def _lay_out(draw, lines, gap=82):
    for i, (text, size, bold) in enumerate(lines):
        x = 80 if i >= 3 else 200  # headings a bit to the right
        _draw(draw, (x, 60 + i * gap), text, size, bold=bold)


# ---------- phone-photo effects ----------

def _apply(img: Image.Image, variant: str, rnd: random.Random) -> Image.Image:
    if variant == "rotated":
        angle = rnd.choice([-1, 1]) * rnd.uniform(1.5, 3.0)
        return img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor="white")
    if variant == "blurred":
        return img.filter(ImageFilter.GaussianBlur(radius=1.2))
    return img


DOCS = {"aadhaar": aadhaar, "community": community, "income": income, "marksheet": marksheet}


def generate(out_dir: Path = OUT_DIR) -> dict:
    """Create every fake image + answers.json. Same output every run (fixed random seed)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(2026)
    answers = {}
    for pi, person in enumerate(PEOPLE, start=1):
        for di, (doc_type, make) in enumerate(DOCS.items()):
            lang = "en+ta" if doc_type == "aadhaar" else ("ta" if (pi + di) % 2 else "en")
            variant = VARIANTS[(pi + di + pi // 2) % len(VARIANTS)]
            img, fields = make(person, rnd, lang)
            img = _apply(img, variant, rnd)
            fname = f"p{pi}_{doc_type}_{lang.replace('+', '')}_{variant}.jpg"
            img.save(out_dir / fname, format="JPEG", quality=90)
            answers[fname] = {"doc_type": doc_type, "lang": lang, "variant": variant, "fields": fields}
    (out_dir / "answers.json").write_text(json.dumps(answers, ensure_ascii=False, indent=2), encoding="utf-8")
    return answers


if __name__ == "__main__":
    answers = generate()
    print(f"Wrote {len(answers)} fake documents + answers.json to {OUT_DIR}")
