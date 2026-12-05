"""Phase 5: agent graph (Run A + Run B), final report, score formula, rate limit, save buttons, /api/report."""
import json
import logging
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import graph
from app.agent.final_report import FAIL_PENALTY, WARN_PENALTY, official_deadline, readiness_score
from app.config import Settings
from app.db import session as db_session
from app.db.models import GoChunk
from app.eligibility.engine import default_schemes, load_scheme
from app.extract.pipeline import DocResult
from app.privacy.aadhaar_mask import MaskResult
from app.rag import explain as explain_mod
from app.web.ratelimit import RateLimiter
from eval.generate_fakes import OUT_DIR, generate
from tests.test_aadhaar_mask import needs_tesseract
from tests.test_rag import FakeGemini, vec

JPEG = b"\xff\xd8\xff"
CONSENT = {"consent": "yes", "adult": "yes"}
BC = "bc_mbc_dnc_postmatric"
BC_URL = "https://bcw.tn.gov.in/sub_page/8"
UG_GOVT = {"course_level": "ug", "college_type": "government"}
RANK = {"fail": 0, "warn": 1, "confirm": 2}


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


def aadhaar(name="ARUN KUMAR S", dob="2005-03-14", gender="male"):
    return {"doc_type": "aadhaar", "fields": {"name": name, "dob": dob, "gender": gender}}


def marksheet(name="ARUN KUMAR S", dob="2005-03-14"):
    return {"doc_type": "marksheet", "fields": {"name": name, "dob": dob}}


def community(name="ARUN KUMAR S", code="MBC"):
    return {"doc_type": "community", "fields": {"name": name, "community": code, "issue_date": "2025-04-01"}}


def income(name="ARUN KUMAR S", amount=96000):
    return {"doc_type": "income", "fields": {"name": name, "annual_income": amount, "issue_date": "2025-02-04"}}


# ---------- score formula ----------

def items(fails=0, warns=0, passes=0):
    return [{"status": "fail"}] * fails + [{"status": "warn"}] * warns + [{"status": "pass"}] * passes


def test_score_formula():
    assert readiness_score(items(passes=8), False) == 100
    assert readiness_score(items(fails=1, passes=5), False) == 100 - FAIL_PENALTY
    assert readiness_score(items(warns=1, passes=5), False) == 100 - WARN_PENALTY
    assert readiness_score(items(fails=2, warns=1), False) == 100 - 2 * FAIL_PENALTY - WARN_PENALTY
    assert readiness_score(items(fails=9), False) == 0  # never below 0
    assert readiness_score(items(passes=8), True) == 0  # not eligible -> 0 (the banner explains why)


def test_a_fail_costs_more_than_a_warn():
    assert readiness_score(items(fails=1), False) < readiness_score(items(warns=1), False) < 100


async def test_unknown_eligibility_does_not_lower_the_score():
    # Everything matches; income is missing so the income rule is "unknown" -> listed under "To confirm".
    docs = [aadhaar(), marksheet(), community(), {"doc_type": "income", "fields": {"name": "ARUN KUMAR S"}}]
    report = await graph.run_check(docs, BC, UG_GOVT, want_explanation=False)
    assert report["eligibility"]["result"] == "unknown"
    assert any(s["kind"] == "eligibility" and s["priority"] == "confirm" for s in report["steps"])
    issue_date_ok = not any(s["priority"] in ("fail", "warn") for s in report["steps"])
    assert issue_date_ok and report["score"] == 100 and report["status"] == "to_confirm"


# ---------- Run B: ordering, banner, privacy ----------

async def test_fix_plan_is_ordered_fail_warn_confirm():
    docs = [aadhaar(), marksheet(dob="2005-03-15"),  # DOB mismatch -> fail
            community(name=""),  # empty name -> warn
            ]  # income certificate missing -> fail; income unknown + expiry not checked -> confirm
    report = await graph.run_check(docs, BC, UG_GOVT, want_explanation=False)
    prios = [s["priority"] for s in report["steps"]]
    assert prios == sorted(prios, key=RANK.get)
    codes = {p: [s["code"] for s in report["steps"] if s["priority"] == p] for p in RANK}
    assert set(codes["fail"]) == {"doc_missing", "dob_mismatch"}
    assert codes["warn"] == ["name_empty"]
    assert "income" in codes["confirm"] and "expiry_not_checked" in codes["confirm"]
    assert report["status"] == "fix_needed"
    assert report["score"] == 100 - 2 * FAIL_PENALTY - WARN_PENALTY
    for s in report["steps"]:  # every step: English + Tamil fix text and an official link
        assert s["fix"]["en"] and s["fix"]["ta"] and s["title"]["en"] and s["title"]["ta"]
        assert s["source_url"].startswith("https://") and ".gov.in" in s["source_url"]


async def test_not_eligible_banner_has_reason_and_source():
    docs = [aadhaar(), marksheet(), community(code="OC"), income()]
    report = await graph.run_check(docs, BC, UG_GOVT, want_explanation=False)
    assert report["status"] == "not_eligible" and report["score"] == 0
    [reason] = report["not_eligible"]
    assert reason["code"] == "community" and reason["source_url"] == BC_URL and reason["source_quote"]
    assert "Community" in reason["title"]["en"] and reason["title"]["ta"]


async def test_report_never_contains_personal_values(caplog):
    caplog.set_level(logging.INFO)
    docs = [aadhaar("SECRETNAME K", "2001-02-03"), marksheet("OTHERNAME P", "2001-02-04"), community("SECRETNAME K"),
            income("SECRETNAME K", 123457)]
    report = await graph.run_check(docs, BC, UG_GOVT)
    text = json.dumps(report, ensure_ascii=False) + caplog.text
    for value in ("SECRETNAME", "OTHERNAME", "2001-02-03", "2001-02-04", "123457"):
        assert value not in text
    assert "agent step=compare ms=" in caplog.text and "agent step=report ms=" in caplog.text  # timings only


# ---------- Run A: graph stops on needs_review; cloud branch ----------

async def test_graph_stops_on_needs_review(monkeypatch, caplog):
    caplog.set_level(logging.INFO)

    def must_not_run(*a, **kw):
        raise AssertionError("the graph must stop after mask when needs_review is true")

    monkeypatch.setattr(graph, "mask_image", lambda b: MaskResult(image=None, needs_review=True))
    monkeypatch.setattr(graph, "read_masked", must_not_run)
    monkeypatch.setattr(graph, "improve_with_cloud", must_not_run)
    result = await graph.run_upload(JPEG + b"x")
    assert result["retake"] is True and result["needs_review"] is True
    assert result["image"] is None and result["fields"] == {} and result["doc_type"] is None
    assert "step=retake" in caplog.text and "step=extract" not in caplog.text


@pytest.mark.parametrize("doc_type, cloud_on, called", [
    ("community", True, True),   # low confidence, allowed type, cloud on -> cloud OCR
    ("aadhaar", True, False),    # Aadhaar never goes to the cloud
    ("unknown", True, False),    # unknown might be an Aadhaar card
    ("community", False, False),  # cloud switched off
])
async def test_cloud_branch_only_when_allowed(monkeypatch, doc_type, cloud_on, called):
    calls = []

    async def fake_cloud(doc):
        calls.append(doc.doc_type)
        return True

    settings = Settings(_env_file=None, enable_cloud_ocr=cloud_on, mistral_api_key="test-key")
    monkeypatch.setattr(graph, "get_settings", lambda: settings)
    monkeypatch.setattr(graph, "mask_image", lambda b: MaskResult(image=JPEG + b"m"))
    monkeypatch.setattr(graph, "read_masked", lambda m: DocResult(mask=m, doc_type=doc_type, fields={}))
    monkeypatch.setattr(graph, "improve_with_cloud", fake_cloud)
    result = await graph.run_upload(JPEG + b"x")
    assert bool(calls) is called and result["retake"] is False and result["doc_type"] == doc_type


async def test_unreadable_image_raises_value_error():
    with pytest.raises(ValueError):
        await graph.run_upload(JPEG + b"broken")


def test_langsmith_tracing_is_forced_off():
    from langsmith.utils import tracing_is_enabled
    assert not tracing_is_enabled()


# ---------- rate limit ----------

def test_rate_limiter_window():
    now = [1000.0]
    rl = RateLimiter(limit=10, window_s=600, clock=lambda: now[0])
    assert all(rl.allow("1.2.3.4") for _ in range(10))
    assert not rl.allow("1.2.3.4")
    assert rl.allow("5.6.7.8")  # another IP has its own budget
    assert 0 < rl.retry_after("1.2.3.4") <= 601
    now[0] += 601
    assert rl.allow("1.2.3.4")  # the window slid past the old requests
    assert "1.2.3.4" not in repr(rl._hits)  # the IP itself is not kept, only a keyed hash


def test_upload_rate_limit_endpoint(client):
    from app.web.routes import UPLOAD_LIMIT
    for _ in range(UPLOAD_LIMIT):  # no consent -> 400, but each request still counts
        assert client.post("/api/extract", data={}, files=[("files", ("a.jpg", JPEG, "image/jpeg"))]).status_code == 400
    r = client.post("/api/extract", data=CONSENT, files=[("files", ("a.jpg", JPEG, "image/jpeg"))])
    assert r.status_code == 429 and r.json()["detail"]["code"] == "rate_limited"
    assert int(r.headers["retry-after"]) > 0
    assert client.post("/api/report", json={}).status_code != 429  # JSON endpoints have no upload limit


def test_page_has_friendly_rate_limit_message(client):
    assert "Please wait about 10 minutes" in client.get("/").text


# ---------- save without storage: print + calendar ----------

def test_no_scheme_has_a_deadline_so_calendar_is_hidden(client):
    assert all(official_deadline(s) is None for s in default_schemes().values())
    html = client.get("/").text
    assert 'id="calendar-btn" hidden' in html and "calendarBtn.hidden = !data.deadline" in html
    assert 'id="print-btn"' in html and "window.print()" in html and "@media print" in html


async def test_report_deadline_is_none_without_official_deadline():
    report = await graph.run_check([aadhaar(), marksheet(), community(), income()], BC, UG_GOVT,
                                   want_explanation=False)
    assert report["deadline"] is None


def test_official_deadline_is_used_only_with_an_official_source():
    base = {"id": "x", "name_en": "X", "name_ta": "எக்ஸ்"}
    good = {**base, "deadline": {"date": date(2027, 1, 31), "source_url": BC_URL, "source_quote": "Last date"}}
    assert official_deadline(good) == {"date": "2027-01-31", "source_url": BC_URL,
                                       "title": {"en": "X", "ta": "எக்ஸ்"}}
    bad = {**base, "deadline": {"date": date(2027, 1, 31), "source_url": "https://example.com", "source_quote": "x"}}
    assert official_deadline(bad) is None


def test_rule_file_with_unofficial_deadline_is_refused(tmp_path):
    f = tmp_path / "x.yaml"
    f.write_text("id: x\ndeadline: {date: 2027-01-31, source_url: https://example.com/x, source_quote: q}\n")
    with pytest.raises(ValueError, match="deadline"):
        load_scheme(f)


# ---------- POST /api/report ----------

def report_body(**kw):
    b = {"consent": True, "adult": True, "scheme": BC, "answers": UG_GOVT,
         "documents": [aadhaar(), marksheet(), community(), income()]}
    return {**b, **kw}


def test_report_endpoint_checks(client):
    r = client.post("/api/report", json=report_body(explain=False))
    assert r.status_code == 200 and r.json()["status"] in ("ready", "to_confirm")
    assert "ARUN" not in r.text and "2005-03-14" not in r.text and "96000" not in r.text
    assert client.post("/api/report", json=report_body(adult=False)).json()["detail"]["code"] == "consent_required"
    assert client.post("/api/report", json=report_body(scheme="nope")).json()["detail"]["code"] == "unknown_scheme"
    # Gender / community / income come from the documents: sending them (or a name) as answers is refused.
    r = client.post("/api/report", json=report_body(answers={**UG_GOVT, "name": "Vignesh S"}))
    assert r.status_code == 422 and "Vignesh" not in r.text
    assert client.post("/api/report", json=report_body(answers={"gender": "male"})).status_code == 422


# ---------- end to end: fake document photos -> final report (Gemini mocked) ----------

@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()
    real = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: fake.handler(request))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw))
    return fake


@needs_tesseract
def test_end_to_end_fake_documents_to_final_report(client, gemini, session_factory, monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    if not (OUT_DIR / "answers.json").exists():
        generate()
    truth = json.loads((OUT_DIR / "answers.json").read_text(encoding="utf-8"))
    with session_factory.begin() as s:
        s.add(GoChunk(scheme_id=BC, source_url=BC_URL, title="BC post-matric", chunk_index=0,
                      text="Annual parental income should not exceed Rs.2.5 lakh.", embedding=vec(0)))
    monkeypatch.setattr(explain_mod, "get_settings", lambda: Settings(_env_file=None, gemini_api_key="test-key"))
    monkeypatch.setattr(db_session, "SessionLocal", session_factory)

    # Run A: upload Priya's 4 fake documents (BC, female, income 1,50,000).
    names = ["p2_aadhaar_enta_blurred.jpg", "p2_community_ta_clean.jpg", "p2_income_en_rotated.jpg",
             "p2_marksheet_ta_clean.jpg"]
    files = [("files", (n, (OUT_DIR / n).read_bytes(), "image/jpeg")) for n in names]
    r = client.post("/api/extract", data=CONSENT, files=files)
    assert r.status_code == 200
    results = r.json()["results"]
    assert [x["doc_type"] for x in results] == ["aadhaar", "community", "income", "marksheet"]

    # The user checks the form and confirms (here: fixes nothing, like a hurried user).
    documents = [{"doc_type": x["doc_type"], "fields": {k: v["value"] for k, v in x["fields"].items()}}
                 for x in results]

    # Run B: confirmed details -> final report.
    r = client.post("/api/report", json={"consent": True, "adult": True, "scheme": BC, "documents": documents,
                                         "answers": {**UG_GOVT, "ug_course": "degree_3yr"}})
    assert r.status_code == 200
    report = r.json()
    assert report["status"] in ("ready", "to_confirm", "check_needed")  # same person: no ❌
    assert not report["not_eligible"] and report["counts"]["fail"] == 0
    assert report["eligibility"]["result"] == "eligible"  # BC + 3-year UG degree in a Government college
    assert 0 <= report["score"] <= 100 and report["deadline"] is None
    prios = [s["priority"] for s in report["steps"]]
    assert prios == sorted(prios, key=RANK.get)
    assert report["explanation"]["source"] == "gemini"

    # Privacy: no personal value in the report, in anything sent to Gemini, or in the logs.
    personal = [str(v) for n in names for v in truth[n]["fields"].values()] + ["150000", "1,50,000"]
    sent = "\n".join(gemini.bodies)
    assert gemini.bodies
    for value in personal:
        if len(value) > 3:  # skip short codes like "BC" that are also public rule words
            assert value not in r.text and value not in sent and value not in caplog.text, value


# ---------- odd one out: one grouped step for the one different document ----------

async def name_steps(docs):
    report = await graph.run_check(docs, BC, UG_GOVT, want_explanation=False)
    return report, [s for s in report["steps"] if s["code"].startswith("name_")]


async def test_aadhaar_name_odd_gives_one_grouped_step():
    report, steps = await name_steps([aadhaar(name="KAVIN RAJ M"), marksheet(), community(), income()])
    assert [s["code"] for s in steps] == ["name_odd_one"]  # not 3 pairwise "Aadhaar ↔ x" steps
    step = steps[0]
    assert step["priority"] == "fail" and step["docs"][0] == "aadhaar" and step["idx"][0] == 0
    assert sorted(step["idx"]) == [0, 1, 2, 3]  # the page lists every document's name (browser side)
    assert step["title"]["en"] == "Aadhaar card name is different from your other documents"
    assert "Aadhaar Seva Kendra" in step["fix"]["en"] and "ஆதார் சேவை" in step["fix"]["ta"]


async def test_marksheet_name_odd_points_to_the_marksheet():
    report, steps = await name_steps([aadhaar(), marksheet(name="KAVIN RAJ M"), community(), income()])
    assert [s["code"] for s in steps] == ["name_odd_one"]
    assert steps[0]["docs"][0] == "marksheet" and steps[0]["idx"][0] == 1
    assert "school or the exam board" in steps[0]["fix"]["en"] and "தேர்வு வாரிய" in steps[0]["fix"]["ta"]


async def test_certificate_name_odd_points_to_the_issuing_office():
    report, steps = await name_steps([aadhaar(), marksheet(), community(name="KAVIN RAJ M"), income()])
    assert steps[0]["code"] == "name_odd_one" and steps[0]["docs"][0] == "community"
    assert "e-Sevai" in steps[0]["fix"]["en"]


async def test_two_against_two_keeps_pairwise_steps():
    report, steps = await name_steps([aadhaar(), marksheet(), community(name="KAVIN RAJ M"),
                                      income(name="KAVIN RAJ M")])
    codes = [s["code"] for s in steps]
    assert "name_odd_one" not in codes and codes.count("name_mismatch") == 2  # Aadhaar ↔ community, Aadhaar ↔ income


async def test_two_documents_only_keeps_the_pair():
    report, steps = await name_steps([aadhaar(name="KAVIN RAJ M"), marksheet()])
    assert [s["code"] for s in steps] == ["name_mismatch"]


async def test_grouped_step_counts_once_in_the_score():
    report, _ = await name_steps([aadhaar(name="KAVIN RAJ M"), marksheet(), community(), income()])
    assert report["counts"]["fail"] == 1 and report["score"] == 100 - FAIL_PENALTY


def test_dob_odd_one_is_grouped_the_same_way():
    from app.agent.final_report import group_odd_ones
    from app.matching.compare import agreement, check_dob, make_docs
    second = {"doc_type": "marksheet", "fields": {"name": "ARUN KUMAR S", "dob": "2005-03-14"}}
    docs = make_docs([aadhaar(dob="2006-07-21"), marksheet(), second])
    items = group_odd_ones(check_dob(docs), agreement(docs))
    assert [(i["code"], i["status"], i["idx"][0], i["fix_key"]) for i in items] == \
        [("dob_odd_one", "fail", 0, "fix_dob_aadhaar")]
    # only two documents with a date of birth (the usual set): no vote, the pair stays
    docs = make_docs([aadhaar(dob="2006-07-21"), marksheet()])
    assert [i["code"] for i in group_odd_ones(check_dob(docs), agreement(docs))] == ["dob_mismatch"]


async def test_grouped_report_has_no_names_or_dates():
    report = await graph.run_check([aadhaar(name="KAVIN RAJ M", dob="2006-07-21"), marksheet(), community(),
                                    income()], BC, UG_GOVT, want_explanation=False)
    text = json.dumps(report, ensure_ascii=False)
    for secret in ("KAVIN", "ARUN", "2006-07-21", "2005-03-14", "96000"):
        assert secret not in text
    assert any(s["code"] == "name_odd_one" for s in report["steps"])


def test_agreement_table_is_anonymous():
    from app.matching.compare import agreement, make_docs
    table = agreement(make_docs([aadhaar(name="KAVIN RAJ M"), marksheet(), community()]))
    assert set(table) == {"name", "dob"} and len(table["name"]) == 3  # every pair
    for row in table["name"] + table["dob"]:
        assert set(row) == {"idx", "docs", "status"} and row["status"] in ("pass", "warn", "fail")
    assert "KAVIN" not in json.dumps(table) and "2005" not in json.dumps(table)


async def test_odd_aadhaar_next_to_tamil_certificates_is_grouped():
    # Tamil vs English letters is only ⚠️ (safety floor); the wrong Aadhaar still gets one grouped ❌ step
    report, steps = await name_steps([aadhaar(name="KAVIN RAJ M"), community(name="அருண் குமார் எஸ்"),
                                      income(), marksheet(name="அருண் குமார் எஸ்")])
    assert [(s["code"], s["priority"]) for s in steps] == [("name_odd_one", "fail")]


async def test_same_person_in_two_scripts_is_not_grouped():
    # English Aadhaar, Tamil certificates of the SAME person: only ⚠️, never turned into a ❌
    report, steps = await name_steps([aadhaar(), community(name="அருண் குமார் எஸ்"), income(name="அருண் குமார் எஸ்"),
                                      marksheet(name="அருண் குமார் எஸ்")])
    assert "name_odd_one" not in [s["code"] for s in steps] and all(s["priority"] != "fail" for s in steps)
