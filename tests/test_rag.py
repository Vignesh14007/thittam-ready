"""Phase 4: RAG store, Gemini explanation (always mocked: never the real API) and /api/eligibility."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings
from app.db import session as db_session
from app.db.models import EMBED_DIM, GoChunk
from app.eligibility.engine import check_eligibility, default_schemes
from app.eligibility.messages import static_explanation
from app.rag import explain as explain_mod
from app.rag.explain import anonymous_facts, explain
from app.rag.store import MAX_CHARS, PAGE_BREAK, Source, chunk_text, load_sources, parse_source, save_chunks, search

PP_URL = "https://tnsocialwelfare.tn.gov.in/ta/node/6617"
ST_URL = "https://tntribalwelfare.tn.gov.in/Pages/PostMatric.php"


def vec(i: int) -> list[float]:
    """A one-hot vector: easy to know which chunk is closest."""
    v = [0.0] * EMBED_DIM
    v[i] = 1.0
    return v


class FakeGemini:
    """Stands in for the Gemini REST API. Records every request body exactly as it would be sent."""

    def __init__(self):
        self.status = 200
        self.answer = {"en": "You can apply. Source: " + ST_URL, "ta": "நீங்கள் விண்ணப்பிக்கலாம். மூலம்: " + ST_URL}
        self.query_vec = vec(0)
        self.bodies: list[str] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "generativelanguage.googleapis.com"
        self.bodies.append(request.content.decode())
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"code": self.status}})
        body = json.loads(request.content)
        if request.url.path.endswith(":batchEmbedContents"):
            return httpx.Response(200, json={"embeddings": [{"values": self.query_vec} for _ in body["requests"]]})
        text = self.answer if isinstance(self.answer, str) else json.dumps(self.answer, ensure_ascii=False)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()
    real = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: fake.handler(request))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw))
    return fake


@pytest.fixture
def chunks_db(session_factory):
    with session_factory.begin() as s:
        s.add_all([
            GoChunk(scheme_id="sc_st_postmatric", source_url=ST_URL, title="ST post-matric", chunk_index=0,
                    text="Parent / Guardian's annual income should not exceed ₹2.50 lakh.", embedding=vec(0)),
            GoChunk(scheme_id="sc_st_postmatric", source_url=ST_URL, title="ST post-matric", chunk_index=1,
                    text="Maintenance Allowance table", embedding=vec(1)),
            GoChunk(scheme_id="pudhumai_penn", source_url=PP_URL, title="Pudhumai Penn", chunk_index=0,
                    text="அரசுப் பள்ளி", embedding=vec(0)),
        ])
    return session_factory


KEY = Settings(gemini_api_key="test-key")
NO_KEY = Settings(gemini_api_key="")


def st_result(income=187654):
    scheme = default_schemes()["sc_st_postmatric"]
    return scheme, check_eligibility(scheme, {"course_level": "ug", "community": "ST", "annual_income": income})


# ---------- chunking + store ----------

def test_every_saved_source_parses():
    sources = load_sources()
    assert len(sources) >= 7
    for s in sources:
        assert s.source_url.startswith("https://") and s.schemes and s.body.strip()


def test_parse_source_needs_a_header():
    with pytest.raises(ValueError):
        parse_source("no header here")
    s = parse_source("source_url: https://bcw.tn.gov.in/x\nschemes: a, b\n---\nbody")
    assert (s.schemes, s.body) == (["a", "b"], "body")


def test_chunk_text_size_overlap_and_page_breaks():
    lines = [f"line {i} " + "word " * 30 for i in range(40)]
    body = "\n".join(lines[:20] + [PAGE_BREAK] + lines[20:] + ["x " * 1000])  # one very long line too
    chunks = chunk_text(body)
    assert all(len(c) <= MAX_CHARS for c in chunks)
    assert not any(PAGE_BREAK in c for c in chunks)
    assert chunks[0].splitlines()[-1] == chunks[1].splitlines()[0]  # overlap keeps a rule's context
    assert all(line.strip() in "\n".join(chunks) for line in lines)  # nothing lost


def test_search_gives_closest_chunks_of_that_scheme_only(chunks_db):
    found = search(chunks_db, "sc_st_postmatric", vec(1), k=1)
    assert found == [{"source_url": ST_URL, "title": "ST post-matric", "text": "Maintenance Allowance table"}]
    assert {c["source_url"] for c in search(chunks_db, "sc_st_postmatric", vec(0), k=5)} == {ST_URL}


def test_save_chunks_replaces_old_rows(session_factory):
    src = Source(ST_URL, "t", ["sc_st_postmatric"], "")
    for _ in range(2):
        with session_factory.begin() as s:
            save_chunks(s, src, ["a", "b"], [vec(0), vec(1)])
    assert len(search(session_factory, "sc_st_postmatric", vec(0), k=10)) == 2


# ---------- explanation: privacy ----------

def test_anonymous_facts_uses_a_fixed_list_of_keys():
    scheme, result = st_result()
    result["conditions"][0]["user_value"] = "Vignesh 187654"  # even if a future change adds a field...
    result["name"] = "Vignesh"
    facts = json.dumps(anonymous_facts(scheme, result), ensure_ascii=False)
    assert "Vignesh" not in facts and "187654" not in facts  # ...it is not sent


async def test_gemini_request_contains_no_personal_values(gemini, chunks_db):
    scheme, result = st_result(income=187654)
    out = await explain(scheme, result, KEY, chunks_db)
    assert out["source"] == "gemini" and out["en"].startswith("You can apply")
    assert len(gemini.bodies) == 2  # 1 query embedding + 1 explanation
    sent = "\n".join(gemini.bodies)
    for personal in ("187654", "1,87,654", "187,654", "annual_income", "\"answers\""):
        assert personal not in sent
    prompt = json.loads(gemini.bodies[1])["contents"][0]["parts"][0]["text"]
    assert ST_URL in prompt and "should not exceed" in prompt  # grounded in official text
    assert "Maintenance Allowance" in prompt or "income" in prompt


# ---------- explanation: fallback ----------

async def test_no_key_uses_static_text_and_never_calls_gemini(gemini, chunks_db):
    scheme, result = st_result()
    out = await explain(scheme, result, NO_KEY, chunks_db)
    assert out["source"] == "static" and gemini.bodies == []
    assert out["en"] == static_explanation(result, "en") and out["ta"] == static_explanation(result, "ta")


@pytest.mark.parametrize("status", [429, 500, 403])
async def test_gemini_error_or_free_tier_limit_falls_back(gemini, chunks_db, status):
    gemini.status = status
    scheme, result = st_result()
    out = await explain(scheme, result, KEY, chunks_db)
    assert out["source"] == "static" and ST_URL in out["en"]


@pytest.mark.parametrize("answer", ["not json", json.dumps({"en": "only english"}), json.dumps({"en": "", "ta": ""}),
                                    json.dumps({"en": "x" * 5000, "ta": "y"})])
async def test_bad_gemini_answer_falls_back(gemini, chunks_db, answer):
    gemini.answer = answer
    scheme, result = st_result()
    assert (await explain(scheme, result, KEY, chunks_db))["source"] == "static"


async def test_ingest_embedding_waits_and_retries_after_429(gemini, monkeypatch):
    from app.rag import gemini as gemini_mod
    monkeypatch.setattr(gemini_mod, "RETRY_WAIT_S", 0)
    statuses = iter([429, 429, 200])
    real_handler = gemini.handler

    def flaky(request):
        gemini.status = next(statuses)
        return real_handler(request)
    gemini.handler = flaky
    assert len(await gemini_mod.embed(["a"], "k", "m", retries=2)) == 1
    gemini.handler, gemini.status = real_handler, 429  # the website path (retries=0) does not wait
    with pytest.raises(httpx.HTTPStatusError):
        await gemini_mod.embed(["a"], "k", "m")


async def test_empty_index_falls_back(gemini, session_factory):
    scheme, result = st_result()
    assert (await explain(scheme, result, KEY, session_factory))["source"] == "static"
    assert len(gemini.bodies) == 1  # only the query embedding; no generate call without official text


async def test_database_error_falls_back(gemini):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    broken = sessionmaker(bind=create_engine("sqlite+pysqlite:///:memory:"))  # no tables
    scheme, result = st_result()
    assert (await explain(scheme, result, KEY, broken))["source"] == "static"


# ---------- POST /api/eligibility ----------

@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


def body(**kw):
    b = {"consent": True, "adult": True, "lang": "en", "scheme": "sc_st_postmatric",
         "answers": {"course_level": "ug", "community": "ST", "annual_income": 187654, "gender": "female"}}
    return {**b, **kw}


def test_eligibility_endpoint_static(client):
    r = client.post("/api/eligibility", json=body())
    assert r.status_code == 200
    data = r.json()
    assert (data["version"], data["result"]) == ("college", "eligible")
    assert all(c["citation"]["source_url"] == ST_URL and c["title"] and c["text"] for c in data["conditions"])
    assert data["explanation"]["source"] == "static"
    assert "187654" not in r.text  # the answer never echoes the user's values


def test_eligibility_endpoint_needs_consent_and_known_fields(client):
    assert client.post("/api/eligibility", json=body(adult=False)).json()["detail"]["code"] == "consent_required"
    assert client.post("/api/eligibility", json=body(scheme="nope")).json()["detail"]["code"] == "unknown_scheme"
    # Names (or any extra field) are refused, and the error doesn't echo them.
    bad = body(answers={"course_level": "ug", "name": "Vignesh S"})
    r = client.post("/api/eligibility", json=bad)
    assert r.status_code == 422 and "Vignesh" not in r.text
    r = client.post("/api/eligibility", json=body(answers={"course_level": "phd"}))
    assert r.status_code == 422


def test_eligibility_endpoint_with_gemini_sends_nothing_personal(client, gemini, chunks_db, monkeypatch):
    monkeypatch.setattr(explain_mod, "get_settings", lambda: KEY)
    monkeypatch.setattr(db_session, "SessionLocal", chunks_db)
    r = client.post("/api/eligibility", json=body())
    assert r.json()["explanation"]["source"] == "gemini"
    sent = "\n".join(gemini.bodies)
    assert gemini.bodies and "187654" not in sent and "female" not in sent


def test_page_has_the_two_extra_questions(client):
    html = client.get("/").text
    assert 'id="course-level"' in html and 'id="govt-school"' in html
    assert 'value="rte_then_government"' in html
    assert "அரசு உதவி பெறும்" in client.get("/?lang=ta").text


def test_page_has_college_type_and_first_graduate_questions(client):
    html = client.get("/").text
    assert 'id="college-type"' in html and 'id="first-grad"' in html and 'value="self_financing"' in html
    assert "முதல் பட்டதாரி" in client.get("/?lang=ta").text


def test_eligibility_endpoint_college_type_and_help_line(client):
    answers = {"course_level": "ug", "community": "BC", "annual_income": 120000, "first_graduate": "yes"}
    r = client.post("/api/eligibility", json=body(scheme="bc_mbc_dnc_postmatric", lang="ta",
                                                  answers={**answers, "college_type": "self_financing"}))
    income = next(c for c in r.json()["conditions"] if c["code"] == "income")
    assert income["result"] == "unknown" and "கல்வி உதவித்தொகைப் பிரிவு" in income["help"]
    r = client.post("/api/eligibility", json=body(scheme="bc_mbc_dnc_postmatric",
                                                  answers={**answers, "college_type": "aided"}))
    assert r.json()["result"] == "eligible"
    assert client.post("/api/eligibility", json=body(answers={"college_type": "private"})).status_code == 422


def test_page_has_hidden_ug_course_and_seat_quota_questions(client):
    html = client.get("/").text
    assert 'id="ug-course-box" class="hidden' in html and 'id="seat-quota-box" class="hidden' in html
    assert 'value="professional_4yr"' in html and 'value="management"' in html
    assert 'courseLevel.value === "ug"' in html and 'collegeType.value === "self_financing"' in html
    ta = client.get("/?lang=ta").text
    assert "4 ஆண்டு தொழில்முறைப் படிப்பு" in ta and "நிர்வாக ஒதுக்கீடு" in ta


def test_eligibility_endpoint_ug_course_and_seat_quota(client):
    base = {"course_level": "ug", "community": "BC", "annual_income": 400000}
    def result(**kw):
        return client.post("/api/eligibility", json=body(scheme="bc_mbc_dnc_postmatric",
                                                         answers={**base, **kw})).json()["result"]
    assert result(college_type="government", ug_course="degree_3yr") == "eligible"
    assert result(college_type="government", ug_course="professional_4yr") == "not_eligible"
    assert result(college_type="self_financing", seat_quota="management") == "unknown"
    assert client.post("/api/eligibility", json=body(answers={"ug_course": "5yr"})).status_code == 422
    assert client.post("/api/eligibility", json=body(answers={"seat_quota": "nri"})).status_code == 422
