"""Milestone 4 Stage C: one report for 1-3 ticked schemes (POST /api/report/combined)."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Settings
from app.rag import explain as explain_mod
from app.schemes.catalog import get_scheme
from app.web.texts import TEXTS

THREE = ["bc_mbc_dnc_postmatric", "pudhumai_penn", "higher_education_special_scholarship"]
NAME, NAME_TA, ODD_NAME, DOB = "PRIYA DHARSHINI R", "பிரியா தர்ஷினி", "MEENA KUMARI L", "2004-11-02"


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def docs(odd=False, marksheet=False):
    out = [{"doc_type": "aadhaar", "fields": {"name": NAME, "dob": DOB, "gender": "female"}},
           {"doc_type": "community", "fields": {"name": NAME_TA, "community": "BC", "issue_date": "2025-05-10"}},
           {"doc_type": "income", "fields": {"name": ODD_NAME if odd else NAME, "annual_income": 150000,
                                             "issue_date": "2025-03-21"}}]
    if marksheet:
        out.append({"doc_type": "marksheet", "fields": {"name": NAME_TA, "dob": DOB}})
    return out


def post(client, schemes=THREE, documents=None, answers=None, **extra):
    body = {"consent": True, "adult": True, "schemes": schemes, "documents": documents or docs(),
            "answers": answers if answers is not None else {"course_level": "ug"}, "explain": False, **extra}
    return client.post("/api/report/combined", json=body)


# ---------- document problems once ----------

def test_document_problems_appear_once_with_three_schemes(client):
    r = post(client, documents=docs(odd=True)).json()
    codes = [s["code"] for s in r["documents"]["steps"]]
    assert codes.count("name_odd_one") == 1  # the income certificate is the odd one, shown ONCE
    for sec in r["schemes"]:
        for step in sec["steps"]:
            assert not step["code"].startswith(("name_", "dob_", "gender_"))  # never repeated per scheme
    assert len(r["schemes"]) == 3


def test_document_problems_count_in_every_score(client):
    clean = {s["scheme"]: s["score"] for s in post(client, documents=docs(marksheet=True)).json()["schemes"]}
    odd = {s["scheme"]: s["score"] for s in post(client, documents=docs(odd=True, marksheet=True)).json()["schemes"]}
    for sid in THREE:
        assert odd[sid] == clean[sid] - 25  # one grouped ❌ costs 25 once, in each scheme


def test_sections_follow_the_ticked_order(client):
    order = ["higher_education_special_scholarship", "pudhumai_penn"]
    assert [s["scheme"] for s in post(client, schemes=order).json()["schemes"]] == order


# ---------- per-scheme documents ----------

def test_per_scheme_missing_and_bring_documents(client):
    r = post(client).json()
    by = {s["scheme"]: s["documents"] for s in r["schemes"]}
    assert by["bc_mbc_dnc_postmatric"]["missing"] == ["marksheet"]
    assert by["pudhumai_penn"]["missing"] == ["marksheet"]
    assert by["higher_education_special_scholarship"]["missing"] == []
    for sid in THREE:
        expected = [d.doc for d in get_scheme(sid).documents_required if d.use == "reminder_only"]
        assert by[sid]["bring"] == expected
    with_marksheet = post(client, documents=docs(marksheet=True)).json()
    assert all(not s["documents"]["missing"] for s in with_marksheet["schemes"])


def test_missing_document_is_a_scheme_step_not_a_shared_one(client):
    r = post(client).json()
    assert not any(s["code"] == "doc_missing" for s in r["documents"]["steps"])
    by = {sec["scheme"]: [s["code"] for s in sec["steps"] if s["priority"] == "fail"] for sec in r["schemes"]}
    assert by["bc_mbc_dnc_postmatric"] == ["doc_missing"] and by["pudhumai_penn"] == ["doc_missing"]
    assert "doc_missing" not in by["higher_education_special_scholarship"]


def test_how_to_apply_both_languages_with_contact(client):
    r = post(client, schemes=["higher_education_special_scholarship"]).json()
    how = r["schemes"][0]["how_to_apply"]
    assert how["channel"] == "online_portal"
    assert len(how["steps"]["en"]) == len(how["steps"]["ta"]) >= 1
    assert how["steps"]["en"][-1]["label"] == TEXTS["en"]["step_label_contact"]
    assert how["steps"]["ta"][-1]["label"] == TEXTS["ta"]["step_label_contact"]


def test_eligibility_per_scheme(client):
    r = post(client, documents=docs(marksheet=True),
             answers={"course_level": "ug", "college_type": "government", "govt_school_6_12": "government"}).json()
    by = {s["scheme"]: s for s in r["schemes"]}
    assert by["pudhumai_penn"]["status"] in ("ready", "to_confirm") and not by["pudhumai_penn"]["not_eligible"]
    tamizh = post(client, schemes=["tamizh_pudhalvan"]).json()["schemes"][0]  # a girl: gender rule fails
    assert tamizh["status"] == "not_eligible" and tamizh["score"] == 0


# ---------- privacy: "Type exactly this" is browser-only ----------

def test_type_exactly_values_never_in_any_server_response(client, caplog):
    caplog.set_level(logging.INFO)
    responses = [post(client, documents=docs(odd=True)).text,
                 post(client, documents=docs(odd=True), explain=True).text,
                 client.post("/api/suitable", json={"consent": True, "adult": True, "documents": docs(odd=True),
                                                    "answers": {"course_level": "ug"}}).text]
    for text in responses:
        for value in (NAME, NAME_TA, ODD_NAME, DOB, "02/11/2004", "PRIYA", "150000"):
            assert value not in text
    for value in (NAME, NAME_TA, ODD_NAME, DOB):
        assert value not in caplog.text
    assert "combined report: schemes=" in caplog.text


def test_type_exactly_box_is_made_in_the_browser(client):
    html = client.get("/").text
    js = html.split("function typeExactlyBox")[1].split("function schemeSection")[0]
    assert "aadhaar.confirmed.name" in js and "aadhaar.confirmed.dob" in js and "fetch(" not in js


# ---------- at most one Gemini call ----------

def _fake_gemini(monkeypatch, fail=False):
    calls = {"embed": 0, "generate": 0}

    async def embed(texts, *a, **k):
        calls["embed"] += 1
        return [[0.0] * 3 for _ in texts]

    async def generate(prompt, *a, **k):
        calls["generate"] += 1
        calls["prompt"] = prompt
        if fail:
            raise ValueError("busy")
        return json.dumps({"en": "Simple explanation.", "ta": "எளிய விளக்கம்."})

    monkeypatch.setattr(explain_mod.gemini, "embed", embed)
    monkeypatch.setattr(explain_mod.gemini, "generate_json", generate)
    monkeypatch.setattr(explain_mod, "search", lambda sf, sid, vec, k: [
        {"source_url": "https://bcw.tn.gov.in/x", "title": "Official", "text": "official text"}])
    monkeypatch.setattr(explain_mod, "get_settings",
                        lambda: Settings(_env_file=None, gemini_api_key="test-key"))
    return calls


def test_at_most_one_gemini_call_for_three_schemes(client, monkeypatch):
    calls = _fake_gemini(monkeypatch)
    r = post(client, documents=docs(odd=True), explain=True).json()
    assert calls["generate"] == 1 and calls["embed"] == 1
    assert r["explanation"]["source"] == "gemini"
    # Gemini got anonymous codes + official text only: no name, date or income.
    for value in (NAME, NAME_TA, ODD_NAME, DOB, "150000"):
        assert value not in calls["prompt"]
    for sid in THREE:
        assert get_scheme(sid).name_en in calls["prompt"]


def test_gemini_failure_falls_back_to_static_text_for_every_scheme(client, monkeypatch):
    calls = _fake_gemini(monkeypatch, fail=True)
    ex = post(client, explain=True).json()["explanation"]
    assert calls["generate"] == 1 and ex["source"] == "static"
    for sid in THREE:
        assert get_scheme(sid).name_en in ex["en"] and get_scheme(sid).name_ta in ex["ta"]


def test_explanation_deadline_is_5_seconds():
    assert explain_mod.EXPLAIN_TIMEOUT_S == 5


def _slow_gemini(monkeypatch, where):
    """Gemini that hangs (far past the deadline) at `where` = embed | generate. The deadline is shortened so the
    test is fast; the real value is checked above."""
    import asyncio
    calls = _fake_gemini(monkeypatch)
    monkeypatch.setattr(explain_mod, "EXPLAIN_TIMEOUT_S", 0.3)
    real = {"embed": explain_mod.gemini.embed, "generate": explain_mod.gemini.generate_json}

    async def slow(*a, **k):
        await asyncio.sleep(30)
        return await real[where](*a, **k)

    monkeypatch.setattr(explain_mod.gemini, "embed" if where == "embed" else "generate_json", slow)
    return calls


@pytest.mark.parametrize("where", ["embed", "generate"])
def test_slow_gemini_combined_report_uses_static_text_quickly(client, monkeypatch, where):
    import time
    _slow_gemini(monkeypatch, where)
    start = time.monotonic()
    r = post(client, explain=True)
    assert time.monotonic() - start < 3
    ex = r.json()["explanation"]
    assert r.status_code == 200 and ex["source"] == "static"
    for sid in THREE:
        assert get_scheme(sid).name_en in ex["en"]


@pytest.mark.parametrize("where", ["embed", "generate"])
def test_slow_gemini_single_report_uses_static_text_quickly(client, monkeypatch, where):
    import time
    _slow_gemini(monkeypatch, where)
    body = {"consent": True, "adult": True, "scheme": "bc_mbc_dnc_postmatric", "documents": docs(),
            "answers": {"course_level": "ug"}, "explain": True}
    start = time.monotonic()
    r = client.post("/api/report", json=body)
    assert time.monotonic() - start < 3
    assert r.status_code == 200 and r.json()["explanation"]["source"] == "static"


async def test_each_gemini_http_call_has_the_5_second_timeout(monkeypatch):
    """Connect + read timeout on the HTTP client itself, so a dead network fails in 5 s, not 30."""
    import httpx
    seen = []
    real = httpx.AsyncClient

    def client_factory(**kw):
        seen.append(kw["timeout"])
        return real(transport=httpx.MockTransport(lambda req: httpx.Response(503)), **kw)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    settings = Settings(_env_file=None, gemini_api_key="test-key")
    scheme = {"id": "bc_mbc_dnc_postmatric", "name_en": "BC"}
    result = {"result": "eligible", "version": "college", "conditions": []}
    assert (await explain_mod.explain(scheme, result, settings, session_factory=object()))["source"] == "static"
    assert (await explain_mod.explain_many([(scheme, result)], settings, session_factory=object()))["source"] \
        == "static"
    assert seen == [5, 5]


def test_no_gemini_when_explain_is_off(client, monkeypatch):
    calls = _fake_gemini(monkeypatch)
    assert post(client, explain=False).json()["explanation"] is None
    assert calls["generate"] == 0 and calls["embed"] == 0


# ---------- validation ----------

def test_validation(client):
    assert post(client, schemes=[]).status_code == 422
    assert post(client, schemes=THREE + ["sc_st_postmatric"]).status_code == 422          # max 3
    assert post(client, schemes=["pudhumai_penn", "pudhumai_penn"]).status_code == 400    # twice
    assert post(client, schemes=["pm_yasasvi_prematric"]).status_code == 400              # browse_only
    assert post(client, schemes=["no_such"]).status_code == 400
    assert post(client, consent=False).status_code == 400
    assert post(client, answers={"gender": "male"}).status_code == 422                    # from documents only


# ---------- the page ----------

def test_page_has_ticks_and_combined_report(client):
    html = client.get("/").text
    assert 'box.type = "checkbox"' in html and "ticked.length >= 3" in html   # max 3 ticks
    assert 'fetch("/api/report/combined"' in html
    for part in ('docSec.id = "combined-documents"', 'box.id = "type-exactly"', 'before.id = "before-apply"'):
        assert part in html
    for lang in ("en", "ta"):
        c = TEXTS[lang]["combined"]
        assert len(c["before_items"]) == 3
        assert TEXTS[lang]["finder"]["tick"]


def test_print_layout(client):
    html = client.get("/").text
    css = html.split("@media print")[1].split("</style>")[0]
    assert ".no-print, header, footer, dialog { display: none !important; }" in css
    assert ".print-only { display: block !important; }" in css
    assert "@page { size: A4" in css
    js = html.split("function showCombined")[1].split("// Numbered fix-plan cards")[0]
    assert 'printHead.className = "print-only' in js                    # title + date on paper
    assert 'back.className = "no-print' in js                           # "Change schemes" isn't printed
    assert "parts = { printHead, card, main, sources: src }" in js      # same print path as the one-scheme report
    assert "hidden break-all print:inline" in js                        # full source URLs on paper
    for fn in ("schemeSection", "typeExactlyBox"):
        assert "avoid-break" in html.split(f"function {fn}")[1][:1200]  # cards don't split across pages
    assert 'addEventListener("click", () => { openAllForPrint(); window.print(); })' in html


# ---------- folded scheme sections (short report on phones) ----------

def test_scheme_sections_are_folded_with_a_one_line_summary(client):
    html = client.get("/").text
    sec = html.split("function schemeSection")[1].split("function openAllForPrint")[0]
    assert 'document.createElement("details")' in sec and ".open = true" not in sec   # starts closed
    summary = html.split("function schemeSummary")[1].split("function schemeSection")[0]
    assert 'createElement("summary")' in summary
    # status icon · scheme name · score · "N things to do"
    assert "STATUS_ICON[sec.status]" in summary and "sec.scheme_name[LANG]" in summary
    assert '" · " + sec.score + "/100 · " + todoText(sec.steps.length)' in summary
    assert "T.report_status[sec.status]" in summary   # the full status words for screen readers
    # "Your documents" is a plain section: always open
    docs_part = html.split("function showCombined")[1]
    assert 'docSec.id = "combined-documents"' in docs_part
    assert 'createElement("details")' not in docs_part.split('docSec.id = "combined-documents"')[0][-300:]


@pytest.mark.parametrize("lang, none, one, many", [
    ("en", "Nothing to do", "1 thing to do", "3 things to do"),
    ("ta", "செய்ய வேண்டியது எதுவும் இல்லை", "1 செய்ய வேண்டியது", "3 செய்ய வேண்டியவை"),
])
def test_things_to_do_texts(lang, none, one, many):
    c = TEXTS[lang]["combined"]
    assert (c["todo_none"], c["todo_one"], c["todo_n"].replace("{n}", "3")) == (none, one, many)


def test_print_opens_every_folded_section(client):
    html = client.get("/").text
    css = html.split("@media print")[1].split("</style>")[0]
    assert "details.combined-scheme > summary { display: none !important; }" in css
    assert "details.combined-scheme::details-content { content-visibility: visible !important;" in css
    assert 'window.addEventListener("beforeprint", openAllForPrint)' in html
    assert 'window.addEventListener("afterprint"' in html          # folded again after printing
    assert '{ openAllForPrint(); window.print(); }' in html.split('nextAction === "print"')[1][:60]


# ---------- "What this means": 2 lines + Read more ----------

@pytest.mark.parametrize("lang, more, less", [("en", "Read more", "Show less"),
                                              ("ta", "மேலும் படிக்க", "குறைவாகக் காட்டு")])
def test_read_more_texts(client, lang, more, less):
    assert (TEXTS[lang]["read_more"], TEXTS[lang]["show_less"]) == (more, less)
    page = client.get(f"/?lang={lang}").text
    t = json.loads(page.split("const T = ")[1].split(";\n")[0])
    assert (t["read_more"], t["show_less"]) == (more, less)


def test_explanation_is_folded_to_two_lines_in_both_reports(client):
    html = client.get("/").text
    block = html.split("function explanationBlock")[1].split("// Print / Save as PDF")[0]
    assert '"explain-text mt-1 line-clamp-2' in block                           # first 2 lines
    assert 'setAttribute("aria-expanded", "false")' in block and "aria-controls" in block
    assert 'text.classList.toggle("line-clamp-2", !open)' in block
    assert "open ? T.show_less : T.read_more" in block
    assert '"explain-toggle no-print' in block                             # no button on paper
    for report in ("function showCombined", "function showFinalReport"):
        assert "main.push(...explanationBlock(ex, data.summary));" in html.split(report)[1][:6000]
    from pathlib import Path
    assert ".line-clamp-2{" in (Path(__file__).parents[1] / "app/web/static/app.css").read_text()  # pre-built CSS


def test_print_shows_the_full_explanation(client):
    css = client.get("/").text.split("@media print")[1].split("</style>")[0]
    assert ".explain-text { display: block !important; -webkit-line-clamp: unset !important;" in css
    assert "overflow: visible !important; }" in css
