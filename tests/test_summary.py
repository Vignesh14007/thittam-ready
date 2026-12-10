"""The one-line summary at the top of "What this means": made from the report results, never by Gemini."""
import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent.summary import document_problems, summary_line
from tests.test_agent import aadhaar, community, income, marksheet
from tests.test_combined import _fake_gemini


def elig(result, unknown=0):
    return {"result": result, "conditions": [{"code": "x", "result": "unknown"}] * unknown
            + [{"code": "y", "result": "eligible"}]}


OK = []  # no document problems
ONE = [{"code": "name_odd_one", "status": "fail"}]
TWO = [{"code": "name_mismatch", "status": "warn"}, {"code": "dob_mismatch", "status": "fail"}]


@pytest.mark.parametrize("results, docs, en, ta", [
    # one scheme (single-scheme report)
    ([elig("eligible")], OK,
     "You look eligible for this scheme · Your documents look consistent",
     "இந்தத் திட்டத்திற்கு நீங்கள் தகுதியானவராகத் தெரிகிறது · உங்கள் ஆவணங்கள் ஒன்றுக்கொன்று பொருந்துகின்றன"),
    ([elig("unknown", 2)], ONE,
     "You may be eligible for this scheme · 2 things to confirm · 1 document problem to fix first",
     "இந்தத் திட்டத்திற்கு நீங்கள் தகுதியானவராக இருக்கலாம் · 2 விஷயங்களை உறுதி செய்ய வேண்டும் · "
     "முதலில் சரிசெய்ய வேண்டிய ஆவணப் பிரச்சினை: 1"),
    ([elig("unknown", 1)], OK,
     "You may be eligible for this scheme · 1 thing to confirm · Your documents look consistent",
     "இந்தத் திட்டத்திற்கு நீங்கள் தகுதியானவராக இருக்கலாம் · 1 விஷயத்தை உறுதி செய்ய வேண்டும் · "
     "உங்கள் ஆவணங்கள் ஒன்றுக்கொன்று பொருந்துகின்றன"),
    ([elig("not_eligible")], TWO,
     "You don't look eligible for this scheme · 2 document problems to fix first",
     "இந்தத் திட்டத்திற்கு நீங்கள் தகுதியானவராகத் தெரியவில்லை · முதலில் சரிசெய்ய வேண்டிய ஆவணப் பிரச்சினைகள்: 2"),
    # combined report: all eligible
    ([elig("eligible")] * 3, OK,
     "You look eligible for all 3 schemes · Your documents look consistent",
     "3 திட்டங்களுக்கும் நீங்கள் தகுதியானவராகத் தெரிகிறது · உங்கள் ஆவணங்கள் ஒன்றுக்கொன்று பொருந்துகின்றன"),
    # some eligible, some possibly
    ([elig("eligible"), elig("eligible"), elig("unknown", 3)], ONE,
     "You look eligible for 2 of 3 schemes · 1 scheme to confirm · 1 document problem to fix first",
     "3 திட்டங்களில் 2 திட்டங்களுக்கு நீங்கள் தகுதியானவராகத் தெரிகிறது · 1 திட்டத்தை உறுதி செய்ய வேண்டும் · "
     "முதலில் சரிசெய்ய வேண்டிய ஆவணப் பிரச்சினை: 1"),
    ([elig("eligible"), elig("unknown"), elig("unknown")], OK,
     "You look eligible for 1 of 3 schemes · 2 schemes to confirm · Your documents look consistent",
     "3 திட்டங்களில் 1 திட்டத்திற்கு நீங்கள் தகுதியானவராகத் தெரிகிறது · 2 திட்டங்களை உறுதி செய்ய வேண்டும் · "
     "உங்கள் ஆவணங்கள் ஒன்றுக்கொன்று பொருந்துகின்றன"),
    # eligible + not eligible: nothing to confirm
    ([elig("eligible"), elig("not_eligible")], OK,
     "You look eligible for 1 of 2 schemes · Your documents look consistent",
     "2 திட்டங்களில் 1 திட்டத்திற்கு நீங்கள் தகுதியானவராகத் தெரிகிறது · "
     "உங்கள் ஆவணங்கள் ஒன்றுக்கொன்று பொருந்துகின்றன"),
    # none eligible yet, some possibly
    ([elig("unknown"), elig("unknown"), elig("not_eligible")], TWO,
     "No scheme is decided yet · 2 schemes to confirm · 2 document problems to fix first",
     "எந்தத் திட்டமும் இன்னும் முடிவாகவில்லை · 2 திட்டங்களை உறுதி செய்ய வேண்டும் · "
     "முதலில் சரிசெய்ய வேண்டிய ஆவணப் பிரச்சினைகள்: 2"),
    # none eligible
    ([elig("not_eligible")] * 3, OK,
     "You don't look eligible for any of these 3 schemes · Your documents look consistent",
     "இந்த 3 திட்டங்களில் எதற்கும் நீங்கள் தகுதியானவராகத் தெரியவில்லை · "
     "உங்கள் ஆவணங்கள் ஒன்றுக்கொன்று பொருந்துகின்றன"),
])
def test_summary_cases(results, docs, en, ta):
    assert summary_line(results, docs) == {"en": en, "ta": ta}


def test_document_problems_are_only_name_dob_gender_checks():
    items = [{"code": "name_odd_one", "status": "fail"}, {"code": "gender_mismatch", "status": "warn"},
             {"code": "name_match", "status": "pass"},            # fine: not a problem
             {"code": "doc_missing", "status": "fail"},           # per scheme, shown in its section
             {"code": "cert_expired", "status": "fail"},          # per scheme, shown in its section
             {"code": "expiry_not_checked", "status": "skip"}]
    assert document_problems(items) == 2


# ---------- both reports return it ----------

@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _docs(odd=False):
    return [aadhaar(), marksheet(), community(), income(name="MEENA KUMARI L" if odd else "ARUN KUMAR S")]


def test_single_report_has_the_summary(client):
    body = {"consent": True, "adult": True, "scheme": "bc_mbc_dnc_postmatric", "explain": False,
            "answers": {"course_level": "ug", "college_type": "government", "ug_course": "degree_3yr"}}
    clean = client.post("/api/report", json={**body, "documents": _docs()}).json()["summary"]
    assert clean["en"] == "You look eligible for this scheme · Your documents look consistent"
    odd = client.post("/api/report", json={**body, "documents": _docs(odd=True)}).json()["summary"]
    assert odd["en"].endswith("· 1 document problem to fix first")            # the odd one out, counted once
    assert odd["ta"].endswith("· முதலில் சரிசெய்ய வேண்டிய ஆவணப் பிரச்சினை: 1")


def test_combined_report_has_the_summary(client):
    body = {"consent": True, "adult": True, "explain": False, "answers": {"course_level": "ug"},
            "schemes": ["bc_mbc_dnc_postmatric", "pudhumai_penn", "higher_education_special_scholarship"]}
    r = client.post("/api/report/combined", json={**body, "documents": _docs(odd=True)}).json()
    results = [s["status"] for s in r["schemes"]]
    assert len(results) == 3
    assert r["summary"]["en"].endswith("· 1 document problem to fix first")
    assert "3 schemes" in r["summary"]["en"] or "No scheme" in r["summary"]["en"]
    for value in ("ARUN", "MEENA", "2005-03-14", "96000"):                   # counts only, no personal values
        assert value not in r["summary"]["en"] and value not in r["summary"]["ta"]


def test_summary_never_comes_from_gemini(client, monkeypatch):
    calls = _fake_gemini(monkeypatch)  # Gemini answers "Simple explanation."
    body = {"consent": True, "adult": True, "explain": True, "answers": {"course_level": "ug"},
            "schemes": ["bc_mbc_dnc_postmatric", "pudhumai_penn"], "documents": _docs()}
    with_ai = client.post("/api/report/combined", json=body).json()
    without = client.post("/api/report/combined", json={**body, "explain": False}).json()
    assert calls["generate"] == 1 and with_ai["explanation"]["source"] == "gemini"
    assert with_ai["summary"] == without["summary"]
    assert "Simple explanation" not in with_ai["summary"]["en"]


def test_page_shows_the_summary_first_and_unfolded(client):
    html = client.get("/").text
    block = html.split("function explanationBlock")[1].split("// Print / Save as PDF")[0]
    head = block.split("if (!ex) return out;")[0]
    assert 'para(summary[LANG], "report-summary' in head          # before the 2-line text, never clamped
    assert "line-clamp" not in head
