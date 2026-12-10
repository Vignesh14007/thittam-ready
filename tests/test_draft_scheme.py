"""Milestone 2: the scheme drafting tool (scripts/draft_scheme.py + scripts/fetch_official.py).

Gemini is ALWAYS mocked (a fake `call`, or httpx.MockTransport); the network is never used.
"""
import copy
import datetime as dt
import json
import ssl

import httpx
import pytest
import yaml

from app.schemes.catalog import CatalogError, load_catalog, load_file
from scripts import draft_scheme as ds
from scripts import fetch_official as fo

URL = "https://tnadw.tn.gov.in/scholarships/test-scheme"
TODAY = dt.date(2026, 12, 9)
TEXT = """Special Test Scholarship
Parent / Guardian annual income should not exceed Rs.2.50 lakh
Studying in a Government / aided school
Annual incentive amount for students staying in hostels.
Required Documents Community Certificate Bank account details
Apply online through the Postmatric Scholarship Portal.
பள்ளித் தலைமை ஆசிரியர் வழியாக விண்ணப்பிக்கவும்.
"""


def saved_source(folder, text=TEXT, url=URL, method="web page, converted to plain text"):
    """An official text already saved in data/go_pdfs/, so save() reuses it (no network)."""
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / "test_source.txt"
    p.write_text(f"source_url: {url}\nfetched_on: 2026-12-09\ntitle: Test\nschemes: other_scheme\n"
                 f"method: {method}\n---\n{text}", encoding="utf-8")
    return p


def answer(**changes) -> dict:
    """What Gemini returns: a college scheme with real quotes from TEXT (no status / source_type / id)."""
    a = {
        "name_en": "Special Test Scholarship", "name_ta": "சிறப்பு சோதனை உதவித்தொகை", "name_ta_source": "translated",
        "department_en": "Adi Dravidar Welfare", "department_ta": "ஆதிதிராவிடர் நலத்துறை",
        "department_ta_source": "translated", "level": "college",
        "categories": {"level": ["college"], "group": ["sc_st"], "benefit_type": ["hostel"]},
        "who": [{"id": "college", "label_en": "College (UG)", "label_ta": "கல்லூரி (இளநிலை)",
                 "label_ta_source": "translated", "student_levels": ["ug"],
                 "conditions": [
                     {"code": "income", "field": "annual_family_income", "check": "max", "value": 250000,
                      "source_url": URL,
                      "source_quote": "Parent / Guardian annual income should not exceed Rs.2.50 lakh"},
                     {"code": "school_type", "field": "school_type", "check": "one_of", "value": ["govt", "aided"],
                      "source_url": URL, "source_quote": "Studying in a Government / aided school"}]}],
        "benefits_en": "A yearly amount for students in hostels.", "benefits_ta": "விடுதி மாணவர்களுக்கு ஆண்டுத் தொகை.",
        "benefits_ta_source": "translated",
        "benefits_sources": [{"source_url": URL,
                              "source_quote": "Annual incentive amount for students staying in hostels."}],
        "documents_required": [{"doc": "community", "use": "checkable"},
                               {"doc": "bank_passbook", "use": "reminder_only"}],
        "documents_sources": [{"source_url": URL, "source_quote": "Required Documents Community Certificate"}],
        "how_to_apply": {"channel": "online_portal", "portal_url": None,
                         "steps_en": ["Apply online through the scholarship portal."],
                         "steps_ta": ["பள்ளித் தலைமை ஆசிரியர் வழியாக விண்ணப்பிக்கவும்."], "steps_ta_source": "official",
                         "sources": [{"source_url": URL,
                                      "source_quote": "Apply online through the Postmatric Scholarship Portal."}]},
    }
    a.update(changes)
    return a


class FakeGemini:
    """Returns the given answers in order and records every prompt. Never touches the network."""

    def __init__(self, *answers):
        self.answers = [a if isinstance(a, str) else json.dumps(a, ensure_ascii=False) for a in answers]
        self.prompts: list[str] = []

    async def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.answers[len(self.prompts) - 1]


@pytest.fixture
def dirs(tmp_path):
    sources, rules = tmp_path / "go_pdfs", tmp_path / "rules"
    saved_source(sources)
    return {"sources_dir": sources, "drafts_dir": rules / "drafts", "today": TODAY}


async def run(gemini, dirs, scheme_id="test_scheme", urls=(URL,)):
    return await ds.draft(scheme_id, list(urls), gemini, **dirs)


# ---------- only official URLs ----------

@pytest.mark.parametrize("url", ["https://example.com/scheme", "https://tn.gov.in.example.com/x",
                                 "https://gov.in.example.org/x", "ftp://bcw.tn.gov.in/x", "https://notgov.in/x"])
async def test_non_gov_urls_are_refused_before_anything_happens(dirs, url):
    gemini = FakeGemini(answer())
    with pytest.raises(fo.FetchError, match="not an official"):
        await run(gemini, dirs, urls=(URL, url))
    assert gemini.prompts == [] and not dirs["drafts_dir"].exists()


def test_redirect_to_a_non_gov_site_is_refused():
    def handler(request):
        return httpx.Response(302, headers={"location": "https://example.com/elsewhere"})
    with pytest.raises(fo.FetchError, match="redirects to https://example.com"):
        fo.fetch(URL, transport=httpx.MockTransport(handler))


def test_fetch_saves_text_with_header_and_reuses_a_saved_url(tmp_path):
    page = (b"<html><head><title>Test Scheme</title><script>var x=1;</script></head><body>"
            b"<nav>Home | Menu</nav><h1>Eligibility</h1><p>Income should not exceed Rs.2.50 lakh</p>"
            b"<table><tr><td>Class 3</td><td>Rs.500</td></tr></table><footer>Copyright</footer></body></html>")
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=page, headers={"content-type": "text/html"}))
    p = fo.save(URL, "first_scheme", tmp_path, transport, TODAY)
    head, body = p.read_text(encoding="utf-8").split("\n---\n")
    assert head.splitlines() == [f"source_url: {URL}", "fetched_on: 2026-12-09", "title: Test Scheme",
                                 "schemes: first_scheme", f"method: {fo.METHOD_HTML}"]
    assert body.splitlines() == ["Eligibility", "Income should not exceed Rs.2.50 lakh", "Class 3 Rs.500"]
    # the same URL for a second scheme: the saved text is kept (quotes stay valid), the id is added
    never = httpx.MockTransport(lambda r: pytest.fail("must not fetch again"))
    assert fo.save(URL, "second_scheme", tmp_path, never, TODAY) == p
    assert "schemes: first_scheme, second_scheme" in p.read_text(encoding="utf-8")


def test_pdf_text_layer_or_ocr_only_for_a_scan(monkeypatch):
    monkeypatch.setattr(fo, "_pdftotext", lambda path: ["Income limit Rs.2.50 lakh " * 20, ""])
    monkeypatch.setattr(fo, "_ocr_pages", lambda path: pytest.fail("a typed PDF is never OCR'd"))
    method, text = fo.pdf_to_text(b"%PDF-1.4 typed")
    assert method == fo.METHOD_PDF and "Rs.2.50 lakh" in text
    monkeypatch.setattr(fo, "_pdftotext", lambda path: ["  ", "\n"])  # a scan: no text layer
    monkeypatch.setattr(fo, "_ocr_pages", lambda path: ["page one", "page two"])
    method, text = fo.pdf_to_text(b"%PDF-1.4 scan")
    assert "OCR" in method and text == f"page one\n{fo.PAGE_BREAK}\npage two"


# ---------- certificates ----------

def test_certificates_are_always_checked():
    ctx = fo.tls_context()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert not ctx.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN  # an extra intermediate is never a trust anchor


def _fake_chain(monkeypatch, tmp_path, verifies: bool):
    bundle = tmp_path / "certs" / "extra.pem"
    monkeypatch.setattr(fo, "EXTRA_CHAIN", bundle)
    monkeypatch.setattr(fo, "_server_certificate", lambda host: "LEAF")
    monkeypatch.setattr(fo, "_aia_url", lambda pem: "http://ca.example/inter" if pem == "LEAF" else None)
    monkeypatch.setattr(fo, "_download_certificate", lambda url: "-----BEGIN CERTIFICATE-----\nINTER\n"
                                                                 "-----END CERTIFICATE-----\n")
    monkeypatch.setattr(fo, "_is_ca", lambda pem: True)
    monkeypatch.setattr(fo, "_subject", lambda pem: "subject=CN=Test Intermediate\nissuer=CN=Test Root")
    monkeypatch.setattr(fo, "_chain_verifies", lambda leaf, chain: verifies)
    return bundle


def test_missing_intermediate_is_saved_only_when_the_chain_verifies(monkeypatch, tmp_path):
    bundle = _fake_chain(monkeypatch, tmp_path, verifies=False)
    assert fo.fix_missing_intermediate("www.dge.tn.gov.in") == [] and not bundle.exists()
    bundle = _fake_chain(monkeypatch, tmp_path, verifies=True)
    assert fo.fix_missing_intermediate("www.dge.tn.gov.in") == ["subject=CN=Test Intermediate"]
    assert "INTER" in bundle.read_text() and "# for www.dge.tn.gov.in" in bundle.read_text()
    assert fo.fix_missing_intermediate("www.dge.tn.gov.in") == []  # already there: not added twice
    assert bundle.read_text().count("INTER") == 1


def _cert_error_transport():
    def handler(request):
        raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to verify the first certificate")
    return httpx.MockTransport(handler)


def test_unverifiable_certificate_is_refused_unless_the_host_is_allowlisted(monkeypatch, tmp_path):
    monkeypatch.setattr(fo, "fix_missing_intermediate", lambda host: [])
    with pytest.raises(fo.FetchError, match="certificate can't be verified"):
        fo.fetch(URL, transport=_cert_error_transport())
    assert fo.UNVERIFIED_TLS_HOSTS == frozenset()  # empty on purpose

    calls = []

    def handler(request):  # first try fails the certificate check, the allowlisted retry works
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("[SSL: CERTIFICATE_VERIFY_FAILED] unable to verify the first certificate")
        return httpx.Response(200, content=b"<p>" + b"Official text. " * 30 + b"</p>",
                              headers={"content-type": "text/html"})
    monkeypatch.setattr(fo, "UNVERIFIED_TLS_HOSTS", frozenset({"tnadw.tn.gov.in"}))
    p = fo.save(URL, "x_scheme", tmp_path, httpx.MockTransport(handler), TODAY)
    assert f"tls: {fo.TLS_NOT_VERIFIED}" in p.read_text(encoding="utf-8").split("\n---\n")[0]


# ---------- the draft ----------

async def test_good_draft_is_forced_to_needs_confirmation_and_never_loaded(dirs):
    gemini = FakeGemini(answer())
    result = await run(gemini, dirs)
    assert len(gemini.prompts) == 1 and result["dropped"] == [] and result["relabelled"] == []
    data = yaml.safe_load(result["path"].read_text(encoding="utf-8"))
    assert result["path"] == dirs["drafts_dir"] / "test_scheme.yaml"
    assert (data["id"], data["draft"], data["drafted_by"], data["mode"]) == ("test_scheme", True, "ai", "browse_and_check")
    assert data["documents_status"] == "needs_confirmation" and data["sources"] == [URL]
    conds = data["who"][0]["conditions"]
    assert {(c["status"], c["drafted_by"], c["source_type"], c["verified_on"]) for c in conds} == \
        {("needs_confirmation", "ai", "typed", "2026-12-09")}
    # drafts aren't loaded: rules/drafts/ is skipped, and the file itself is refused as a draft
    rules = dirs["drafts_dir"].parent
    assert load_catalog(rules) == {}
    with pytest.raises(CatalogError, match="still a draft"):
        load_file(result["path"])
    # the review checklist: one line per condition with value, quote and URL
    lines = ds.review_checklist(result["data"])
    c1 = next(line for line in lines if line.startswith("C1 "))
    assert "income: annual_family_income max 250000" in c1 and "should not exceed Rs.2.50 lakh" in c1 and URL in c1
    assert sum(line.startswith("C") and line[1].isdigit() for line in lines) == 2


async def test_prompt_holds_only_the_official_text_and_the_rules(dirs):
    gemini = FakeGemini(answer())
    await run(gemini, dirs)
    prompt = gemini.prompts[0]
    assert TEXT.strip() in prompt and URL in prompt
    for must in ("never use outside knowledge", "EXACT", "LEAVE IT OUT", "Never guess numbers", "translated"):
        assert must.lower() in prompt.lower()
    for word in ("medium_of_instruction", "hostel_type", "class_number", "bank_passbook", "first_graduate"):
        assert word in prompt  # the allowed lists are spelled out


async def test_invented_quotes_and_numbers_are_dropped_and_listed(dirs):
    bad = answer()
    conds = bad["who"][0]["conditions"]
    conds.append({"code": "gender", "field": "gender", "check": "one_of", "value": ["female"], "source_url": URL,
                  "source_quote": "Only girl students are eligible"})  # invented
    conds.append({"code": "income2", "field": "annual_family_income", "check": "max", "value": 300000,
                  "source_url": URL,
                  "source_quote": "Parent / Guardian annual income should not exceed Rs.2.50 lakh"})  # wrong number
    conds.append({"code": "other", "field": "gender", "check": "one_of", "value": ["male"],
                  "source_url": "https://bcw.tn.gov.in/sub_page/8", "source_quote": "Studying in a Government"})
    bad["benefits_sources"].append({"source_url": URL, "source_quote": "Rs.12,000 per year"})  # invented
    bad["how_to_apply"]["portal_url"] = "https://umis.tn.gov.in"  # not written in the text
    bad["name_ta_source"] = "official"  # but the name is not in the saved text
    bad["deadline"] = {"date": "2027-01-31", "source_url": URL, "source_quote": "Last date 31.01.2027"}
    result = await run(FakeGemini(bad), dirs)
    dropped = "\n".join(result["dropped"])
    assert "college/gender (quote not found" in dropped
    assert "college/income2 (the number 300000 is not in its own quote)" in dropped
    assert "college/other (source_url https://bcw.tn.gov.in/sub_page/8 is not one of the given sources)" in dropped
    assert "benefits_sources (quote not found" in dropped and "Rs.12,000" in dropped
    assert "portal_url https://umis.tn.gov.in" in dropped and "deadline 2027-01-31" in dropped
    assert len(result["dropped"]) == 6
    assert result["relabelled"] == ["name_ta: marked official but not word for word in the text -> translated"]
    data = result["data"]
    assert [c["code"] for c in data["who"][0]["conditions"]] == ["income", "school_type"]
    assert len(data["benefits_sources"]) == 1 and data["how_to_apply"]["portal_url"] is None
    assert "deadline" not in data and data["name_ta_source"] == "translated"
    assert data["how_to_apply"]["steps_ta_source"] == "official"  # really in the text: kept


async def test_draft_stops_when_no_quote_is_left_for_a_required_part(dirs):
    bad = answer()
    bad["benefits_sources"] = [{"source_url": URL, "source_quote": "an invented benefit sentence"}]
    with pytest.raises(ds.DraftError, match="no longer valid") as e:
        await run(FakeGemini(bad), dirs)
    assert any("benefits_sources" in p for p in e.value.problems)
    assert not (dirs["drafts_dir"] / "test_scheme.yaml").exists()


# ---------- retry at most once ----------

def invalid() -> dict:
    a = answer()
    a["who"][0]["conditions"][1]["field"] = "sex"  # not an allowed profile field
    return a


async def test_one_fix_round_after_schema_errors(dirs):
    gemini = FakeGemini(invalid(), answer())
    result = await run(gemini, dirs)
    assert result["calls"] == 2 and len(gemini.prompts) == 2
    assert "rejected for these reasons" in gemini.prompts[1] and "field" in gemini.prompts[1]
    assert gemini.prompts[1].startswith(gemini.prompts[0])  # same rules + text, plus the errors


async def test_retry_happens_at_most_once(dirs):
    gemini = FakeGemini(invalid(), invalid(), answer())
    with pytest.raises(ds.DraftError, match="after one fix round") as e:
        await run(gemini, dirs)
    assert len(gemini.prompts) == 2  # the third (valid) answer is never asked for
    assert any("field" in p for p in e.value.problems)
    assert not dirs["drafts_dir"].exists()


async def test_broken_json_counts_as_the_one_retry(dirs):
    gemini = FakeGemini("{not json", "[]")
    with pytest.raises(ds.DraftError) as e:
        await run(gemini, dirs)
    assert len(gemini.prompts) == 2 and e.value.problems == ["the answer must be one JSON object"]


async def test_tamil_without_tamil_letters_is_sent_back(dirs):
    bad = answer(benefits_ta="A yearly amount")
    gemini = FakeGemini(bad, answer())
    await run(gemini, dirs)
    assert "benefits_ta: the Tamil text has no Tamil letters" in gemini.prompts[1]


# ---------- school schemes are browse-only ----------

async def test_school_only_scheme_becomes_browse_only_without_checkable_documents(dirs):
    a = answer(level="school", categories={"level": ["school"], "group": ["sc_st"], "benefit_type": ["scholarship"]})
    a["who"][0].update(id="school", student_levels=["class_9_10"])
    a["documents_required"][0]["validity_months"] = 6
    result = await run(FakeGemini(a), dirs)
    data = result["data"]
    assert data["mode"] == "browse_only"
    assert {d["use"] for d in data["documents_required"]} == {"reminder_only"}
    assert all(d.get("validity_months") is None for d in data["documents_required"])


# ---------- the Gemini request itself (mocked transport) ----------

async def test_gemini_request_uses_temperature_zero_and_our_schema(monkeypatch):
    bodies = []
    real = httpx.AsyncClient

    def handler(request):
        assert request.url.host == "generativelanguage.googleapis.com"
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    assert await ds.call_gemini("the prompt", "test-key", "test-model") == "{}"
    config = bodies[0]["generationConfig"]
    assert config["temperature"] == 0 and config["responseMimeType"] == "application/json"
    schema = config["responseJsonSchema"]
    assert "who" in schema["properties"] and "id" not in schema["properties"] and "mode" not in schema["properties"]
    assert "status" not in schema["$defs"]["Condition"]["properties"]  # we force it, Gemini can't choose
    assert bodies[0]["contents"][0]["parts"][0]["text"] == "the prompt"


def test_main_without_a_key_does_nothing(capsys):
    assert ds.main(["--id", "x", "--url", URL]) == 1  # conftest empties GEMINI_API_KEY
    assert "GEMINI_API_KEY is not set" in capsys.readouterr().out


async def test_existing_draft_is_not_overwritten(dirs):
    await run(FakeGemini(answer()), dirs)
    with pytest.raises(ds.DraftError, match="already exists"):
        await run(FakeGemini(answer()), dirs)


def test_forced_fields_ignore_what_gemini_says():
    a = copy.deepcopy(answer())
    a["who"][0]["conditions"][0].update(status="verified", source_type="typed", drafted_by=None)
    a.update(status="paused", mode="browse_and_check", draft=False)
    src = ds.parse_source(f"source_url: {URL}\nschemes: x\nmethod: scanned PDF, read with local Tesseract OCR\n---\n"
                          + TEXT)
    out = ds.force_fields(a, "x", [src], TODAY)
    c = out["who"][0]["conditions"][0]
    assert (c["status"], c["source_type"], c["drafted_by"]) == ("needs_confirmation", "scanned_ocr", "ai")
    assert (out["status"], out["draft"], out["id"]) == ("active", True, "x")


# ---------- reviewer help + the draft eval ----------

async def test_dropped_quote_shows_the_closest_official_line(dirs):
    bad = answer()
    bad["who"][0]["conditions"][1]["source_quote"] = "Studying in a Government or aided school"  # "fixed" by the AI
    result = await run(FakeGemini(bad), dirs)
    assert 'closest official line: "Studying in a Government / aided school"' in result["dropped"][0]


async def test_stopped_draft_keeps_the_checked_data_but_writes_nothing(dirs):
    bad = answer()
    bad["benefits_sources"] = [{"source_url": URL, "source_quote": "an invented benefit sentence"}]
    with pytest.raises(ds.DraftError) as e:
        await run(FakeGemini(bad), dirs)
    assert e.value.data["benefits_sources"] == [] and len(e.value.dropped) == 1
    assert not dirs["drafts_dir"].exists()


def test_draft_eval_compare():
    from eval.run_draft_eval import compare
    ref = yaml.safe_load((ds.RULES_DIR / "pudhumai_penn.yaml").read_text(encoding="utf-8"))
    same = compare(ref, ref)
    assert len(same["matched"]) == 6 and not (same["wrong"] or same["missed"] or same["extra"])
    draft = copy.deepcopy(ref)
    college = draft["who"][1]["conditions"]
    college[1]["value"] = ["female", "male"]  # wrong values
    del college[-1], college[0]                 # missed: the ITI and PG rules (both on student_level)
    college.append({"code": "income", "field": "annual_family_income", "check": "max", "value": 100000})  # extra
    c = compare(ref, draft)
    assert (len(c["matched"]), len(c["wrong"]), len(c["missed"]), len(c["extra"])) == (3, 1, 2, 1)
    assert "gender" in c["wrong"][0] and "pg" in c["missed"][0] and "iti" in c["missed"][1] and "annual_family_income" in c["extra"][0]


async def test_busy_gemini_is_retried_a_few_times_then_stops(monkeypatch):
    real = httpx.AsyncClient
    statuses = [503, 429, 200]
    waits = []

    def handler(request):
        code = statuses.pop(0)
        if code != 200:
            return httpx.Response(code, json={"error": {"code": code}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))

    async def no_sleep(s):
        waits.append(s)
    monkeypatch.setattr(ds.asyncio, "sleep", no_sleep)
    assert await ds.call_gemini("p", "k", "m") == "{}" and waits == [20, 40]
    statuses[:] = [503, 503, 503, 200]
    with pytest.raises(httpx.HTTPStatusError):  # 3 tries, then give up (the 200 is never reached)
        await ds.call_gemini("p", "k", "m")
    assert statuses == [200]
    statuses[:] = [400]
    waits.clear()
    with pytest.raises(httpx.HTTPStatusError):  # a real error (e.g. schema refused) is not retried
        await ds.call_gemini("p", "k", "m")
    assert waits == []


async def test_about_names_the_scheme_when_a_page_has_several(dirs):
    gemini = FakeGemini(answer())
    await ds.draft("test_scheme", [URL], gemini, about="First Generation Graduate tuition fee concession", **dirs)
    assert "The scheme to draft is: First Generation Graduate tuition fee concession" in gemini.prompts[0]
    gemini = FakeGemini(answer())
    await ds.draft("test_scheme", [URL], gemini, overwrite=True, **dirs)
    assert "The scheme to draft is" not in gemini.prompts[0]
