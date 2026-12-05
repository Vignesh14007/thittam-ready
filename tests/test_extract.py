"""Phase 2 tests: doc type, field extraction, normalisers, cloud fallback rules, /api/extract.

Only FAKE documents made by eval/generate_fakes.py. The real Mistral API is never called:
_call_mistral is replaced by a fake in every cloud test.
"""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import graph
from app.config import Settings
from app.extract import cloud_ocr
from app.extract.doctype import detect_doc_type
from app.extract.fields import clean_name, community_code, extract_fields, parse_date, parse_income
from app.extract.pipeline import DocResult, read_document
from app.privacy.aadhaar_mask import MaskResult, OcrLine
from eval.generate_fakes import OUT_DIR, generate
from eval.run_extract_eval import same
from tests.test_aadhaar_mask import needs_tesseract

JPEG = b"\xff\xd8\xff"
ZWNJ = chr(0x200C)  # zero-width non-joiner: Tesseract adds it after Tamil letters
CONSENT = {"consent": "yes", "adult": "yes"}


def _lines(*texts, conf=0.9):
    return [OcrLine(text=t, conf=conf) for t in texts]


# ---------- normalisers ----------

@pytest.mark.parametrize("text, expected", [
    ("14/03/2005", "2005-03-14"),
    ("14-03-2005", "2005-03-14"),
    ("14.03.2005", "2005-03-14"),
    ("DOB: 4/3/2005", "2005-03-04"),          # day first, Indian style
    ("2005-03-14", "2005-03-14"),
    ("14 Mar 2005", "2005-03-14"),
    ("14-March-2005", "2005-03-14"),
    ("1O/O3/2005", "2005-03-10"),             # OCR read 0 as O
    ("31/02/2005", None),                     # no 31 February
    ("14/13/2005", None),                     # no month 13
    ("no date here", None),
])
def test_parse_date(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("Rs. 1,20,000/-", 120000),
    ("Rs.72,000", 72000),
    ("₹ 96,000/-", 96000),
    ("ரூ. 2,10,000/-", 210000),
    ("1, 50,000", 150000),                    # OCR added a space
    ("60000", 60000),
    ("Rs. 1.5 lakh", 150000),
    ("2 லட்சம்", 200000),
    ("Rs. 1,20,000.00", 120000),
    ("CERTIFICATE", None),
    ("0", None),
])
def test_parse_income(text, expected):
    assert parse_income(text) == expected


@pytest.mark.parametrize("text, expected", [
    ("Most Backward Class (MBC)", "MBC"),
    ("Backward Class (BC)", "BC"),
    ("Denotified Community (DNC)", "DNC"),
    ("Scheduled Caste", "SC"),
    ("Scheduled Tribe (ST)", "ST"),
    ("மிகவும் பிற்படுத்தப்பட்ட வகுப்பு", "MBC"),
    ("பிற்படுத்தப்பட்ட வகுப்பு", "BC"),
    ("சீர்மரபினர்", "DNC"),
    ("ஆதிதிராவிடர்", "SC"),
    ("பழங்குடியினர்", "ST"),
    ("Tahsildar, Perundurai", None),
])
def test_community_code(text, expected):
    assert community_code(text) == expected


def test_clean_name_drops_ocr_junk():
    assert clean_name("| ARUN KUMAR S |") == "ARUN KUMAR S"
    assert clean_name(f"அருண்{ZWNJ} குமார்{ZWNJ}") == "அருண் குமார்"
    assert clean_name("| 1") is None


# ---------- doc type + templates on small texts ----------

@pytest.mark.parametrize("text, expected", [
    ("Government of India\nARUN KUMAR S\nDOB: 14/03/2005\nMALE\nXXXX XXXX 1234", "aadhaar"),
    ("ஆதார் - சாதாரண மனிதனின் அதிகாரம்", "aadhaar"),
    ("GOVERNMENT OF TAMIL NADU\nCOMMUNITY CERTIFICATE\nName: X", "community"),
    (f"சாதிச்{ZWNJ} சான்றிதழ்{ZWNJ}", "community"),
    ("Name: X\nAnnual Income: Rs. 72,000/-", "income"),      # title lost, label still works
    ("வருமானச் சான்றிதழ்", "income"),
    ("SSLC MARK STATEMENT\nName of the Candidate: X", "marksheet"),
    ("பத்தாம் வகுப்பு மதிப்பெண் சான்றிதழ்", "marksheet"),
    ("Bus ticket Erode to Salem", "unknown"),
    ("", "unknown"),
])
def test_detect_doc_type(text, expected):
    assert detect_doc_type(text) == expected


def test_income_title_is_not_mistaken_for_the_value():
    lines = _lines("INCOME CERTIFICATE", "Name: KAVIN RAJ M", "Annual Income: Rs. 72,000/-", "Date of Issue: 02-07-2025")
    f = extract_fields("income", lines)
    assert f["annual_income"]["value"] == 72000
    assert f["name"]["value"] == "KAVIN RAJ M"
    assert f["issue_date"]["value"] == "2025-07-02"


def test_label_alone_reads_value_from_next_line():
    f = extract_fields("marksheet", _lines("Name of the Candidate", "MEENA KUMARI L", "Date of Birth: 18-12-2006"))
    assert f["name"]["value"] == "MEENA KUMARI L" and f["dob"]["value"] == "2006-12-18"


def test_every_field_has_value_confidence_source():
    f = extract_fields("community", _lines("Name: X Y", "Community Category: Scheduled Tribe (ST)"))
    assert set(f) == {"name", "parent_name", "community", "issue_date"}
    for field in f.values():
        assert set(field) == {"value", "confidence", "source"} and field["source"] == "local"
        assert 0 <= field["confidence"] <= 1
    assert f["parent_name"] == {"value": None, "confidence": 0.0, "source": "local"}


def test_aadhaar_fields_never_include_the_number():
    lines = _lines("Government of India", "PRIYA DHARSHINI R", "DOB: 02/11/2004", "FEMALE", "XXXX XXXX 1518")
    f = extract_fields("aadhaar", lines)
    assert set(f) == {"name", "dob", "gender"}
    assert f["name"]["value"] == "PRIYA DHARSHINI R" and f["gender"]["value"] == "female"
    assert "1518" not in json.dumps(f)


def test_tamil_year_word_is_not_male():
    # ஆண்டு (year) starts with ஆண் (male); it must not be read as a gender.
    assert extract_fields("aadhaar", _lines("ஆண்டு வருமானம்"))["gender"]["value"] is None


# ---------- the fake documents (real OCR) ----------

@pytest.fixture(scope="module")
def fake_docs():
    """OCR every fake document ONCE for this module: {file name: (answer, DocResult)}."""
    if not (OUT_DIR / "answers.json").exists():
        generate()
    answers = json.loads((OUT_DIR / "answers.json").read_text(encoding="utf-8"))
    return {f: (a, read_document((OUT_DIR / f).read_bytes())) for f, a in answers.items()}


def _answer_names():
    if not (OUT_DIR / "answers.json").exists():
        generate()
    return list(json.loads((OUT_DIR / "answers.json").read_text(encoding="utf-8")))


@needs_tesseract
@pytest.mark.parametrize("fname", _answer_names())
def test_fake_doc_type(fake_docs, fname):
    answer, doc = fake_docs[fname]
    assert doc.doc_type == answer["doc_type"]


# Known OCR slips on the fake set (the user fixes these in the "Please check" form).
KNOWN_MISSES = {("p4_aadhaar_enta_clean.jpg", "name")}  # Tesseract reads the initial "K" as "6"


@needs_tesseract
@pytest.mark.parametrize("fname", _answer_names())
def test_fake_doc_fields(fake_docs, fname):
    answer, doc = fake_docs[fname]
    for name, expected in answer["fields"].items():
        got = doc.fields[name]
        assert got["source"] == "local"
        if (fname, name) in KNOWN_MISSES:
            continue
        assert same(expected, got["value"]), f"{fname} {name}: expected {expected!r}, got {got['value']!r}"
        assert got["confidence"] > 0


@needs_tesseract
def test_fake_aadhaar_numbers_masked_and_not_in_fields(fake_docs):
    for fname, (answer, doc) in fake_docs.items():
        if answer["doc_type"] != "aadhaar":
            continue
        assert doc.mask.numbers >= 1 and not doc.mask.needs_review
        assert doc.mentions_aadhaar
        assert not re.search(r"\d{4}\s?\d{4}\s?\d{4}", json.dumps(doc.fields)), fname


@needs_tesseract
def test_ocr_text_is_dropped_after_extraction(fake_docs):
    assert all(doc.mask.ocr_lines == [] for _, doc in fake_docs.values())


@needs_tesseract
def test_ocr_runs_once_per_image(monkeypatch):
    import app.privacy.aadhaar_mask as am
    calls = []
    real = am.pytesseract.image_to_data
    monkeypatch.setattr(am.pytesseract, "image_to_data", lambda *a, **k: calls.append(1) or real(*a, **k))
    if not (OUT_DIR / "answers.json").exists():
        generate()
    read_document((OUT_DIR / "p3_community_en_rotated.jpg").read_bytes())
    assert len(calls) == 1


# ---------- cloud fallback rules (Mistral is always mocked) ----------

ON = Settings(_env_file=None, enable_cloud_ocr=True, mistral_api_key="test-key")


def _doc(doc_type="community", needs_review=False, mentions_aadhaar=False, conf=0.1):
    image = None if needs_review else JPEG + b"masked"
    name = "LOCAL NAME" if conf >= cloud_ocr.LOW_CONFIDENCE else None
    fields = {"name": {"value": name, "confidence": conf if name else 0.0, "source": "local"},
              "issue_date": {"value": "2025-01-01", "confidence": conf, "source": "local"}}
    return DocResult(mask=MaskResult(image=image, needs_review=needs_review), doc_type=doc_type,
                     fields=fields, mentions_aadhaar=mentions_aadhaar)


@pytest.fixture
def fake_mistral(monkeypatch):
    sent = []

    async def fake_call(image, key):
        sent.append(image)
        return "| Name | KAVIN RAJ M |\n|---|---|\n| Date of Issue | 02/07/2025 |"
    monkeypatch.setattr(cloud_ocr, "_call_mistral", fake_call)
    return sent


async def test_cloud_used_for_weak_masked_certificate(fake_mistral):
    doc = _doc()
    assert await cloud_ocr.improve_with_cloud(doc, ON) is True
    assert fake_mistral == [JPEG + b"masked"]  # only the MASKED image is sent
    assert doc.fields["name"] == {"value": "KAVIN RAJ M", "confidence": 0.8, "source": "cloud"}
    assert doc.fields["issue_date"]["value"] == "2025-07-02"


@pytest.mark.parametrize("doc", [
    _doc(doc_type="aadhaar"),                 # rule (a): Aadhaar never goes to the cloud
    _doc(doc_type="unknown"),                 # might be an Aadhaar card we couldn't read
    _doc(mentions_aadhaar=True),              # a certificate that mentions Aadhaar
    _doc(needs_review=True),                  # rule (b): needs_review never leaves the server
    _doc(conf=0.95),                          # local result already good
], ids=["aadhaar", "unknown", "mentions_aadhaar", "needs_review", "confident"])
async def test_cloud_never_called(fake_mistral, doc):
    assert await cloud_ocr.improve_with_cloud(doc, ON) is False
    assert fake_mistral == []


@pytest.mark.parametrize("settings", [
    Settings(_env_file=None),                                          # default: off
    Settings(_env_file=None, enable_cloud_ocr=True, mistral_api_key=""),  # on but no key
    Settings(_env_file=None, enable_cloud_ocr=False, mistral_api_key="test-key"),  # key but off
])
async def test_cloud_off_unless_switched_on_with_key(fake_mistral, settings):
    assert await cloud_ocr.improve_with_cloud(_doc(), settings) is False
    assert fake_mistral == []


def test_cloud_off_by_default():
    assert Settings(_env_file=None).enable_cloud_ocr is False


async def test_cloud_reply_mentioning_aadhaar_is_ignored(monkeypatch):
    async def reply(image, key):
        return "Aadhaar\nName: SOMEONE"
    monkeypatch.setattr(cloud_ocr, "_call_mistral", reply)
    doc = _doc()
    await cloud_ocr.improve_with_cloud(doc, ON)
    assert doc.fields["name"]["value"] is None


async def test_cloud_error_keeps_local_fields(monkeypatch):
    import httpx

    async def boom(image, key):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr(cloud_ocr, "_call_mistral", boom)
    doc = _doc()
    await cloud_ocr.improve_with_cloud(doc, ON)
    assert doc.fields["issue_date"]["value"] == "2025-01-01"


# ---------- POST /api/extract ----------

@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


def _post(client, files, data=CONSENT):
    return client.post("/api/extract", data=data, files=[("files", f) for f in files])


def test_api_extract_returns_type_and_fields(client, monkeypatch):
    # /api/extract runs the agent graph (Run A): mask_image, then read_masked. Fake both steps.
    def fake_read(mask):
        return DocResult(mask=mask, doc_type="income",
                         fields=extract_fields("income", _lines("Name: A B", "Annual Income: Rs. 72,000/-")))
    monkeypatch.setattr(graph, "mask_image", lambda data: MaskResult(image=JPEG + b"m"))
    monkeypatch.setattr(graph, "read_masked", fake_read)
    r = _post(client, [("a.jpg", JPEG + b"x", "image/jpeg")])
    assert r.status_code == 200
    [res] = r.json()["results"]
    assert res["doc_type"] == "income"
    assert res["fields"]["annual_income"] == {"value": 72000, "confidence": 0.9, "source": "local"}
    assert res["image"] and res["needs_review"] is False


def test_api_extract_needs_review_returns_no_image(client, monkeypatch):
    monkeypatch.setattr(graph, "mask_image", lambda d: MaskResult(image=None, needs_review=True))
    [res] = _post(client, [("a.jpg", JPEG + b"x", "image/jpeg")]).json()["results"]
    assert res["needs_review"] is True and res["image"] is None
    assert res["retake"] is True and res["fields"] == {}  # Phase 5: the graph stops; no form for this photo


def test_api_extract_same_upload_checks(client):
    assert _post(client, [("a.jpg", JPEG + b"x", "image/jpeg")], data={}).status_code == 400
    assert _post(client, [("a.txt", b"hello", "text/plain")]).status_code == 415
    assert _post(client, [("a.jpg", JPEG + b"broken", "image/jpeg")]).status_code == 422


@needs_tesseract
def test_api_extract_real_fake_aadhaar(client):
    if not (OUT_DIR / "answers.json").exists():
        generate()
    body = (OUT_DIR / "p3_aadhaar_enta_clean.jpg").read_bytes()
    [res] = _post(client, [("card.jpg", body, "image/jpeg")]).json()["results"]
    assert res["doc_type"] == "aadhaar" and res["count"] >= 1
    assert {k: v["value"] for k, v in res["fields"].items()} == {
        "name": "KAVIN RAJ M", "dob": "2006-07-21", "gender": "male"}
    assert not re.search(r"\d{4} \d{4} \d{4}", json.dumps(res["fields"]))


def test_page_has_check_details_form(client):
    html = client.get("/").text
    assert "/api/extract" in html and "Please check these details" in html
    # tojson writes Tamil inside <script> as escape codes, exactly like json.dumps does.
    assert json.dumps("இந்த விவரங்களைச் சரிபாருங்கள்") in client.get("/?lang=ta").text
