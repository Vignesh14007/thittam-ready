"""Milestone 5 Stage A: the daily source watcher, the discovery tier and what the site shows.
Every fetch and every GitHub call is mocked: no network."""
import datetime as dt
import html
import json
from pathlib import Path

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from app import main
from app.schemes import status as site_status
from app.schemes.catalog import all_schemes, get_scheme
from scripts import watch_sources as ws

ws._real_saved = ws.saved_copies  # kept for tests that point saved_copies at a temp folder
from scripts.fetch_official import FetchError, Fetched
from app.web.texts import TEXTS

ROOT = Path(__file__).resolve().parent.parent
DAY = dt.date(2026, 12, 10)
PAGE = "https://example.tn.gov.in/scheme"
SCAN = "https://example.tn.gov.in/go-12.pdf"
LIST = "https://example.tn.gov.in/scholarships"

SAVED_LINES = ["Income should not exceed Rs.2.5 lakh.", "Girls studying in Government schools can apply."]


def page_html(lines, extra=""):
    body = "".join(f"<p>{line}</p>" for line in lines)
    return f"<html><head><title>T</title></head><body><nav><a href='/x'>Menu</a></nav>{body}{extra}</body></html>".encode()


def list_html(links):
    cards = "".join(f"<h5>{name}</h5><a href='{href}'>View Full Details</a>" for name, href in links)
    return f"<html><body><h2>Available Scholarship Schemes</h2>{cards}</body></html>".encode()


class FakeScheme:
    """Just what the watcher reads from a catalog scheme."""

    def __init__(self, sid="demo", urls=(PAGE,)):
        self.id, self.name_en, self.status, self.sources = sid, "Demo Scheme", "active", list(urls)

    def model_dump(self, mode=None):
        return {"sources": self.sources, "who": [{"conditions": [{"source_url": u} for u in self.sources]}]}


class Web:
    """Fake *.gov.in: url -> bytes (or an exception to raise)."""

    def __init__(self, pages):
        self.pages = pages
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        if not url.split("/")[2].endswith(".gov.in"):
            raise FetchError("refused: not *.gov.in")
        got = self.pages[url]
        if isinstance(got, Exception):
            raise got
        kind = "application/pdf" if got.startswith(b"%PDF") else "text/html"
        return Fetched(url, url, got, kind)


@pytest.fixture
def files(tmp_path):
    src = tmp_path / "go_pdfs"
    src.mkdir()
    (src / "demo.txt").write_text(f"source_url: {PAGE}\nfetched_on: 2026-12-01\ntitle: Demo\nschemes: demo\n"
                                  f"method: web page, converted to plain text\n---\n" + "\n".join(SAVED_LINES) + "\n",
                                  encoding="utf-8")
    (src / "scan.txt").write_text(f"source_url: {SCAN}\nfetched_on: 2026-12-01\ntitle: G.O.\nschemes: demo\n"
                                  "method: scanned PDF, read with local Tesseract OCR (eng+tam)\n---\nocr text\n",
                                  encoding="utf-8")
    (tmp_path / "known.json").write_text(json.dumps({"catalog": {}, "ignore": {}}))
    return tmp_path


def make_run(files, web, today=DAY, schemes=None, github=None, pages=()):
    return ws.Run(today=today, fetcher=web, github=github or ws.GitHub(repo=None, token=None),
                  schemes=schemes or [FakeScheme()], sources_dir=files / "go_pdfs",
                  status_path=files / "status.json", discovered_path=files / "discovered.json",
                  known_path=files / "known.json", list_pages=pages)


def status(files):
    return json.loads((files / "status.json").read_text())


# ---------- comparing with the saved copy ----------

def test_unchanged_page_opens_nothing(files):
    run = make_run(files, Web({PAGE: page_html(SAVED_LINES, "<p>A new news ticker line</p>")}))
    assert run() is True  # the very first status is always written
    assert run.github.log == []
    s = status(files)["schemes"]["demo"]
    assert s == {"last_checked": "2026-12-10", "source_ok": True, "changed_since_verified": False,
                 "unreachable_days": 0}
    again = make_run(files, Web({PAGE: page_html(SAVED_LINES)}), today=DAY + dt.timedelta(days=1))
    assert again() is False and again.github.log == []   # nothing changed: no commit, no issue


def test_whitespace_and_quote_style_changes_are_not_changes(files):
    live = ["Income  should not\nexceed Rs.2.5 lakh.", "Girls studying in Government schools can apply."]
    run = make_run(files, Web({PAGE: page_html(live)}))
    run()
    assert run.github.log == [] and not status(files)["schemes"]["demo"]["changed_since_verified"]


def test_changed_text_opens_an_issue_with_a_short_diff(files, capsys):
    live = ["Income should not exceed Rs.3 lakh.", "Girls studying in Government schools can apply."]
    run = make_run(files, Web({PAGE: page_html(live)}))
    assert run() is True
    assert run.github.log == [("created", f"Official page changed: Demo Scheme – {PAGE}")]
    out = capsys.readouterr().out
    assert "- Income should not exceed Rs.2.5 lakh." in out and "+ Income should not exceed Rs.3 lakh." in out
    assert "never edits rules" in out
    assert status(files)["schemes"]["demo"]["changed_since_verified"] is True
    assert site_status.under_review("demo", files / "status.json")
    # the same change the next day: already reported, so no second issue or comment
    again = make_run(files, Web({PAGE: page_html(live)}), today=DAY + dt.timedelta(days=1))
    again()
    assert again.github.log == []


def test_new_income_line_opens_an_issue_under_its_own_heading(files, capsys):
    web = Web({PAGE: page_html(SAVED_LINES)})
    make_run(files, web)()                       # first check: nothing new yet
    web.pages[PAGE] = page_html(SAVED_LINES + ["From 2027-28 the annual family income limit is ₹3 lakh."])
    run = make_run(files, web, today=DAY + dt.timedelta(days=1))
    run()
    assert run.github.log == [("created", f"Official page changed: Demo Scheme – {PAGE}")]
    out = capsys.readouterr().out
    assert "### New rule-like lines" in out
    assert "+ From 2027-28 the annual family income limit is ₹3 lakh." in out
    assert "no longer has some lines" not in out.split("would have created")[-1]   # nothing was removed
    assert status(files)["schemes"]["demo"]["changed_since_verified"] is True


def test_new_news_line_opens_nothing(files):
    web = Web({PAGE: page_html(SAVED_LINES)})
    make_run(files, web)()
    web.pages[PAGE] = page_html(SAVED_LINES + ["Hon'ble Minister inaugurated the new hostel building today.",
                                               "Photo gallery updated."])
    run = make_run(files, web, today=DAY + dt.timedelta(days=1))
    run()
    assert run.github.log == [] and not status(files)["schemes"]["demo"]["changed_since_verified"]


@pytest.mark.parametrize("line", ["Students must score 60% marks.", "Age limit: 25 years.", "Last date: 31.01.2027",
                                  "ஆண்டு வருமானம் ரூ.3 இலட்சம்", "கடைசி தேதி 31.01.2027", "தகுதி: 12ஆம் வகுப்பு"])
def test_rule_words_in_english_and_tamil(line):
    assert ws.compare("Old line.", ["Old line.\n" + line]) == ([], ["+ " + line])  # one web page = one reading


def test_rule_like_lines_already_there_at_the_first_check_are_the_start(files):
    """Saved copies trimmed by hand can miss card text such as "up to ₹13,500/yr": not reported on day one."""
    web = Web({PAGE: page_html(SAVED_LINES + ["Fees + academic allowance up to ₹13,500/yr"])})
    run = make_run(files, web)
    run()
    assert run.github.log == [] and not status(files)["schemes"]["demo"]["changed_since_verified"]
    run2 = make_run(files, web, today=DAY + dt.timedelta(days=1))
    run2()
    assert run2.github.log == []


def test_accept_takes_new_rule_like_lines_as_checked(files, monkeypatch):
    web = Web({PAGE: page_html(SAVED_LINES)})
    make_run(files, web)()
    web.pages[PAGE] = page_html(SAVED_LINES + ["Eligibility details are on the portal."])
    make_run(files, web, today=DAY + dt.timedelta(days=1))()
    assert status(files)["schemes"]["demo"]["changed_since_verified"]
    monkeypatch.setattr(ws, "all_schemes", lambda: [FakeScheme()])
    monkeypatch.setattr(ws, "saved_copies", lambda folder=None: ws.__dict__["_real_saved"](files / "go_pdfs"))
    ws.accept(PAGE, DAY, fetcher=web, status_path=files / "status.json")
    assert not status(files)["schemes"]["demo"]["changed_since_verified"]
    run = make_run(files, web, today=DAY + dt.timedelta(days=2))
    run()
    assert run.github.log == [] and not status(files)["schemes"]["demo"]["changed_since_verified"]


def test_diff_is_at_most_40_lines():
    saved = "\n".join(f"Old official line number {i} about the scheme rules" for i in range(60))
    live = "\n".join(f"New official line number {i} about the scheme rules" for i in range(60))
    removed, _ = ws.compare(saved, [live])
    assert len(removed) == ws.MAX_DIFF_LINES and removed[-1].startswith("… (")
    _, new_rules = ws.compare("x", ["\n".join(f"Income limit line {i}" for i in range(60))])
    assert len(new_rules) == ws.MAX_DIFF_LINES and new_rules[-1].startswith("… (")


def test_fixed_page_clears_the_flag(files):
    make_run(files, Web({PAGE: page_html(["Income should not exceed Rs.3 lakh."])}))()
    assert status(files)["schemes"]["demo"]["changed_since_verified"]
    # a human updated the saved copy (here: the page went back) -> no longer under review
    make_run(files, Web({PAGE: page_html(SAVED_LINES)}), today=DAY + dt.timedelta(days=1))()
    assert not status(files)["schemes"]["demo"]["changed_since_verified"]


def test_scanned_pdf_is_compared_by_file_hash(files, monkeypatch):
    monkeypatch.setattr(ws, "_pdf_texts", lambda raw: None)  # a scan: no text layer
    scheme = FakeScheme(urls=(PAGE, SCAN))
    web = Web({PAGE: page_html(SAVED_LINES), SCAN: b"%PDF-1.4 scan v1"})
    run = make_run(files, web, schemes=[scheme])
    run()
    assert run.github.log == [] and "sha256" in status(files)["sources"][SCAN]  # first file = the accepted one
    web.pages[SCAN] = b"%PDF-1.4 scan v2"
    run2 = make_run(files, web, schemes=[scheme], today=DAY + dt.timedelta(days=1))
    run2()
    assert run2.github.log == [("created", f"Official page changed: Demo Scheme – {SCAN}")]
    assert status(files)["schemes"]["demo"]["changed_since_verified"]
    # a human compared it and accepted the new file
    monkeypatch.setattr(ws, "all_schemes", lambda: [scheme])
    ws.accept(SCAN, DAY, fetcher=web, status_path=files / "status.json")
    assert not status(files)["schemes"]["demo"]["changed_since_verified"]


# ---------- unreachable ----------

def test_three_failures_in_a_row_open_an_unreachable_issue(files):
    down = Web({PAGE: FetchError("could not connect")})
    logs = []
    for day in range(4):
        run = make_run(files, down, today=DAY + dt.timedelta(days=day))
        run()
        logs.append(run.github.log)
    assert logs[:2] == [[], []]
    assert logs[2] == [("created", f"Source unreachable: {PAGE}")]
    assert logs[3] == []   # not every day again
    s = status(files)["schemes"]["demo"]
    assert s["unreachable_days"] == 4 and s["source_ok"] is False and s["last_checked"] is None
    assert site_status.under_review("demo", files / "status.json")


def test_two_failures_do_not_warn_and_recovery_resets(files):
    for day in range(2):
        make_run(files, Web({PAGE: httpx.ConnectTimeout("slow")}), today=DAY + dt.timedelta(days=day))()
    assert not site_status.under_review("demo", files / "status.json")
    make_run(files, Web({PAGE: page_html(SAVED_LINES)}), today=DAY + dt.timedelta(days=2))()
    assert status(files)["schemes"]["demo"]["unreachable_days"] == 0


# ---------- discovery ----------

LIST_PAGE = ws.ListPage(LIST, "Demo Department", "டெமோ துறை", "links", link_path=r"^/scholarships/[a-z-]+$")


def test_new_link_opens_an_issue_and_is_added_to_discovered(files, capsys):
    web = Web({PAGE: page_html(SAVED_LINES),
               LIST: list_html([("Overseas Scholarship", "/scholarships/overseas"),
                                ("Demo Scheme", PAGE),                                    # ours (not that path)
                                ("Private site", "https://tahdco.com/scholarships/x")])})  # not *.gov.in
    run = make_run(files, web, pages=(LIST_PAGE,))
    assert run() is True
    assert run.github.log == [("created", "Possible new scheme: Overseas Scholarship")]
    out = capsys.readouterr().out
    assert 'python -m scripts.draft_scheme --id overseas_scholarship --url "https://example.tn.gov.in/scholarships/overseas"' in out
    found = json.loads((files / "discovered.json").read_text())
    assert [(d["name"], d["url"], d["department_en"], d["first_seen"]) for d in found] == [
        ("Overseas Scholarship", "https://example.tn.gov.in/scholarships/overseas", "Demo Department", "2026-12-10")]
    assert "rules" not in found[0] and "who" not in found[0]   # no rules, ever
    # the next day: already known, no second issue
    again = make_run(files, web, pages=(LIST_PAGE,), today=DAY + dt.timedelta(days=1))
    again()
    assert again.github.log == [] and len(json.loads((files / "discovered.json").read_text())) == 1


def test_known_and_ignored_items_are_skipped(files):
    (files / "known.json").write_text(json.dumps({
        "catalog": {"https://example.tn.gov.in/scholarships/postmatric": "demo"},
        "ignore": {"https://example.tn.gov.in/scholarships/portal": "the portal, not a scheme"}}))
    web = Web({PAGE: page_html(SAVED_LINES),
               LIST: list_html([("Post-Matric", "/scholarships/postmatric"), ("Portal", "/scholarships/portal")])})
    run = make_run(files, web, pages=(LIST_PAGE,))
    run()
    assert run.github.log == [] and json.loads((files / "discovered.json").read_text()) == []


def test_catalog_source_links_are_not_discovered(files):
    ours = "https://example.tn.gov.in/scholarships/ours"
    web = Web({ours: page_html(SAVED_LINES), LIST: list_html([("Our scheme", "/scholarships/ours")])})
    run = make_run(files, web, schemes=[FakeScheme(urls=(ours,))], pages=(LIST_PAGE,))
    run()
    assert [t for a, t in run.github.log if t.startswith("Possible")] == []


def test_headings_page_names_and_draft_command():
    page = ws.ListPage("https://bcw.tn.gov.in/sub_page/8", "BC Welfare", "பிற்படுத்தப்பட்டோர் நலத் துறை", "headings",
                       keywords=ws.SCHEME_WORDS)
    raw = (b"<body><strong>1. Pre-Matric Scholarship for OBC Students.</strong><strong>Conditions</strong>"
           b"<strong>How to apply:</strong><strong>WAIVER OF TUITION FEE FOR POLYTECHNIC STUDENTS</strong></body>")
    items = ws.find_schemes_on(page, raw)
    assert [i["name"] for i in items] == ["Pre-Matric Scholarship for OBC Students",
                                          "Waiver Of Tuition Fee For Polytechnic Students"]
    entry = {"id": "x", "url": page.url, "name": items[0]["name"], "listed_on": "headings"}
    assert ws.draft_command(entry).endswith('--about "Pre-Matric Scholarship for OBC Students"')


def test_nothing_is_ever_removed_from_discovered_or_status(files):
    web = Web({PAGE: page_html(SAVED_LINES), LIST: list_html([("Overseas Scholarship", "/scholarships/overseas")])})
    make_run(files, web, pages=(LIST_PAGE,))()
    web.pages[LIST] = list_html([])  # the department page drops the link
    make_run(files, web, pages=(LIST_PAGE,), today=DAY + dt.timedelta(days=1),
             schemes=[FakeScheme(), FakeScheme("other")])()
    make_run(files, web, pages=(LIST_PAGE,), today=DAY + dt.timedelta(days=2))()  # "other" left the catalog
    assert len(json.loads((files / "discovered.json").read_text())) == 1
    assert set(status(files)["schemes"]) == {"demo", "other"}


def test_watcher_never_edits_saved_copies_or_rules(files):
    before = {p.name: p.read_bytes() for p in (files / "go_pdfs").iterdir()}
    rules_before = {p.name: p.read_bytes() for p in (ROOT / "rules").glob("*.yaml")}
    make_run(files, Web({PAGE: page_html(["Completely different text now."])}))()
    assert {p.name: p.read_bytes() for p in (files / "go_pdfs").iterdir()} == before
    assert {p.name: p.read_bytes() for p in (ROOT / "rules").glob("*.yaml")} == rules_before
    assert not (ROOT / "rules" / "drafts" / "demo.yaml").exists()


def test_weekly_commit_even_without_changes(files):
    web = Web({PAGE: page_html(SAVED_LINES)})
    assert make_run(files, web)() is True
    assert make_run(files, web, today=DAY + dt.timedelta(days=3))() is False
    assert make_run(files, web, today=DAY + dt.timedelta(days=7))() is True


# ---------- GitHub: duplicates become comments ----------

def github_mock(open_titles):
    calls = []

    def handler(request: httpx.Request):
        calls.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(200, json=[{"title": t, "number": n} for n, t in enumerate(open_titles, 1)])
        if request.url.path.endswith("/comments"):
            return httpx.Response(201, json={"id": 1})
        return httpx.Response(201, json={"number": 99})

    client = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(handler))
    return ws.GitHub(repo="owner/repo", token="t", client=client), calls


def test_existing_open_issue_gets_a_comment_not_a_new_issue(files):
    title = f"Official page changed: Demo Scheme – {PAGE}"
    gh, calls = github_mock([title])
    make_run(files, Web({PAGE: page_html(["Income should not exceed Rs.3 lakh."])}), github=gh)()
    assert ("POST", "/repos/owner/repo/issues/1/comments") in calls
    assert ("POST", "/repos/owner/repo/issues") not in calls


def test_new_title_creates_an_issue(files):
    gh, calls = github_mock(["Something else"])
    make_run(files, Web({PAGE: page_html(["Income should not exceed Rs.3 lakh."])}), github=gh)()
    assert ("POST", "/repos/owner/repo/issues") in calls
    assert not any(path.endswith("/comments") for _, path in calls)


# ---------- only *.gov.in ----------

def test_tests_and_local_runs_never_post_without_a_token(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "real-looking")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    assert not ws.GitHub().live and ws.GitHub.from_env().live


def test_only_gov_in_sources_are_fetched(files):
    web = Web({PAGE: page_html(SAVED_LINES)})
    make_run(files, web, schemes=[FakeScheme(urls=(PAGE, "https://example.com/blog"))])()
    assert web.asked == [PAGE]
    assert all(".gov.in" in u for s in all_schemes() for u in ws.scheme_sources(s))
    assert all(p.url.split("/")[2].endswith(".gov.in") for p in ws.LIST_PAGES)


def test_site_drops_discovered_entries_that_are_not_official_or_are_ours(tmp_path):
    entries = [
        {"id": "good", "name": "Overseas", "url": "https://tnadw.tn.gov.in/scholarships/overseas",
         "department_en": "ADW", "department_ta": "ஆதிதிராவிடர் நலத் துறை"},
        {"id": "bad_host", "name": "Fake", "url": "https://scholarships-tn.com/x", "department_en": "?",
         "department_ta": "?"},
        {"id": "pudhumai_penn", "name": "Pudhumai Penn", "url": "https://tnsocialwelfare.tn.gov.in/x",
         "department_en": "SW", "department_ta": "ச"},
        {"id": "dup_url", "name": "Again", "url": get_scheme("pudhumai_penn").sources[0], "department_en": "SW",
         "department_ta": "ச"},
    ]
    path = tmp_path / "discovered.json"
    path.write_text(json.dumps(entries))
    assert [d["id"] for d in site_status.discovered(all_schemes(), path)] == ["good"]


# ---------- what the site shows ----------

@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def site_files(tmp_path, monkeypatch):
    st, disc = tmp_path / "status.json", tmp_path / "discovered.json"
    st.write_text(json.dumps({"schemes": {
        "pudhumai_penn": {"last_checked": "2026-12-09", "source_ok": True, "changed_since_verified": True,
                          "unreachable_days": 0},
        "tamizh_pudhalvan": {"last_checked": "2026-12-01", "source_ok": False, "changed_since_verified": False,
                             "unreachable_days": 3},
        "bc_mbc_dnc_postmatric": {"last_checked": "2026-12-09", "source_ok": False,
                                  "changed_since_verified": False, "unreachable_days": 2}}}))
    disc.write_text(json.dumps([{"id": "overseas_scholarship_scheme", "name": "Overseas Scholarship Scheme",
                                 "url": "https://tnadw.tn.gov.in/scholarships/overseas",
                                 "department_en": "Adi Dravidar Welfare Department",
                                 "department_ta": "ஆதிதிராவிடர் நலத் துறை", "first_seen": "2026-12-10"}]))
    monkeypatch.setattr(site_status, "STATUS_PATH", st)
    monkeypatch.setattr(site_status, "DISCOVERED_PATH", disc)
    return st, disc


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_banner_on_changed_or_unreachable_scheme_pages(client, site_files, lang):
    banner = TEXTS[lang]["browse"]["under_review"]
    for sid in ("pudhumai_penn", "tamizh_pudhalvan"):   # changed / unreachable 3 days
        page = html.unescape(client.get(f"/schemes/{sid}?lang={lang}").text)
        assert banner in page and 'id="under-review"' in page
    page = html.unescape(client.get(f"/schemes/bc_mbc_dnc_postmatric?lang={lang}").text)
    assert banner not in page   # unreachable only 2 days: no banner yet


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_last_checked_only_after_the_watcher_ran_else_verified_on(client, site_files, lang):
    b = TEXTS[lang]["browse"]
    watched = {"pudhumai_penn": "2026-12-09", "tamizh_pudhalvan": "2026-12-01", "bc_mbc_dnc_postmatric": "2026-12-09"}
    for s in all_schemes():
        page = html.unescape(client.get(f"/schemes/{s.id}?lang={lang}").text)
        line = page.split('id="last-checked"')[1].split("</p>")[0]
        if s.id in watched:   # the watcher has read its official pages
            assert b["last_checked"].replace("{date}", watched[s.id]) in line and "Verified" not in line, s.id
        else:                 # no watcher run yet: the date a human verified the rules, never "Last checked"
            assert b["verified_on"].replace("{date}", s.catalog_verified_on.isoformat()) in line, s.id
            assert b["last_checked"].split(":")[0] not in line, s.id


@pytest.mark.parametrize("lang, label", [("en", "Verified on: {date}"), ("ta", "விதிகள் சரிபார்க்கப்பட்ட தேதி: {date}")])
def test_verified_on_before_the_first_watcher_run(client, tmp_path, monkeypatch, lang, label):
    monkeypatch.setattr(site_status, "STATUS_PATH", tmp_path / "no_status_yet.json")
    assert TEXTS[lang]["browse"]["verified_on"] == label
    s = get_scheme("pudhumai_penn")
    assert site_status.checked_date(s) == {"kind": "verified", "date": s.catalog_verified_on.isoformat()}
    page = html.unescape(client.get(f"/schemes/pudhumai_penn?lang={lang}").text)
    assert label.replace("{date}", s.catalog_verified_on.isoformat()) in page
    assert TEXTS[lang]["browse"]["last_checked"].split(":")[0] not in page


def test_unreachable_scheme_keeps_its_last_real_check_date(tmp_path):
    st = tmp_path / "status.json"
    st.write_text(json.dumps({"schemes": {"pudhumai_penn": {"last_checked": None, "unreachable_days": 1}}}))
    s = get_scheme("pudhumai_penn")
    assert site_status.checked_date(s, st)["kind"] == "verified"   # never read successfully: no "Last checked"


def test_flagged_schemes_are_still_listed_never_hidden(client, site_files):
    page = client.get("/schemes?lang=en").text
    for s in all_schemes():
        assert f'data-scheme="{s.id}"' in page
    banner = html.unescape(page).count(TEXTS["en"]["browse"]["under_review"])
    assert banner == 2


def test_finder_card_flags_and_closed_listed_last(client, site_files, monkeypatch):
    from app.schemes import finder
    monkeypatch.setattr(finder, "applications_closed", lambda s: s.id == "higher_education_special_scholarship")
    r = finder.find_schemes({"gender": "female", "community": "SC", "annual_income": 100000, "course_level": "ug",
                             "college_type": "government", "govt_school_6_12": "government",
                             "hostel_type": "paid_college_hostel"}, {"aadhaar", "community", "income", "marksheet"})
    items = {x["id"]: x for g in ("likely", "possible", "not_eligible") for x in r[g]}
    assert items["pudhumai_penn"]["under_review"] is True
    assert items["sc_st_postmatric"]["under_review"] is False
    assert items["higher_education_special_scholarship"]["closed"] is True
    group = next(g for g in ("likely", "possible") if any(x["id"] == "higher_education_special_scholarship"
                                                         for x in r[g]))
    ids = [x["id"] for x in r[group]]
    assert len(ids) > 1 and ids[-1] == "higher_education_special_scholarship"   # closed: listed last, never hidden
    html_page = client.get("/").text
    assert "item.under_review" in html_page and "item.closed" in html_page
    assert '"browse_under_review"' in html_page and '"browse_closed"' in html_page


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_closed_badge_renders(client, monkeypatch, lang):
    from app.web import routes
    monkeypatch.setattr(routes, "applications_closed", lambda s: s.id == "pudhumai_penn")
    closed = TEXTS[lang]["browse"]["closed"]
    assert closed in html.unescape(client.get(f"/schemes/pudhumai_penn?lang={lang}").text)
    assert closed not in html.unescape(client.get(f"/schemes/tamizh_pudhalvan?lang={lang}").text)
    listing = html.unescape(client.get(f"/schemes?lang={lang}").text)
    assert listing.count(closed) == 1


def test_applications_closed_only_from_an_official_deadline():
    s = get_scheme("pudhumai_penn")
    assert s.deadline is None and not site_status.applications_closed(s)
    with_deadline = s.model_copy(update={"deadline": type("D", (), {"date": dt.date(2026, 11, 30)})()})
    assert site_status.applications_closed(with_deadline, today=DAY)
    assert not site_status.applications_closed(with_deadline, today=dt.date(2026, 11, 30))


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_discovered_section_and_myscheme_link(client, site_files, lang):
    b = TEXTS[lang]["browse"]
    page = html.unescape(client.get(f"/schemes?lang={lang}").text)
    section = page.split('id="also-official"')[1].split("</section>")[0]
    assert b["also_title"] in section and b["also_note"] in section
    assert "Overseas Scholarship Scheme" in section and 'href="https://tnadw.tn.gov.in/scholarships/overseas"' in section
    assert ("ஆதிதிராவிடர் நலத் துறை" if lang == "ta" else "Adi Dravidar Welfare Department") in section
    assert f'href="https://www.myscheme.gov.in"' in page and b["myscheme"] in page


def test_discovered_schemes_never_reach_the_finder_or_reports(client, site_files):
    from app.schemes import finder
    r = finder.find_schemes({"gender": "female", "community": "SC", "annual_income": 100000, "course_level": "pg"},
                            set())
    ids = {x["id"] for g in ("likely", "possible", "not_eligible") for x in r[g]}
    assert "overseas_scholarship_scheme" not in ids and get_scheme("overseas_scholarship_scheme") is None
    body = {"consent": True, "adult": True, "explain": False, "answers": {"course_level": "pg"},
            "schemes": ["overseas_scholarship_scheme"],
            "documents": [{"doc_type": "aadhaar", "fields": {"name": "A B", "dob": "2004-01-01", "gender": "female"}}]}
    assert client.post("/api/report/combined", json=body).status_code == 400
    single = {**{k: v for k, v in body.items() if k != "schemes"}, "scheme": "overseas_scholarship_scheme"}
    assert client.post("/api/report", json=single).status_code == 400
    assert client.get("/schemes/overseas_scholarship_scheme").status_code == 404


def test_missing_or_broken_status_files_hide_nothing(tmp_path, monkeypatch, client):
    broken = tmp_path / "status.json"
    broken.write_text("{not json")
    monkeypatch.setattr(site_status, "STATUS_PATH", broken)
    monkeypatch.setattr(site_status, "DISCOVERED_PATH", tmp_path / "missing.json")
    page = client.get("/schemes?lang=en").text
    assert all(f'data-scheme="{s.id}"' in page for s in all_schemes()) and 'id="also-official"' not in page
    assert not site_status.under_review("pudhumai_penn")


# ---------- the real files + the workflow ----------

def test_real_status_files_are_valid():
    st = json.loads((ROOT / "rules" / "status.json").read_text())
    assert set(st["schemes"]) >= {s.id for s in all_schemes() if s.status == "active"}
    for v in st["schemes"].values():
        assert set(v) == {"last_checked", "source_ok", "changed_since_verified", "unreachable_days"}
    found = json.loads((ROOT / "rules" / "discovered.json").read_text())
    ids = {s.id for s in all_schemes()}
    for d in found:
        assert d["url"].split("/")[2].endswith(".gov.in") and d["id"] not in ids
        assert {"name", "url", "department_en", "department_ta", "first_seen"} <= set(d)


def test_discovery_known_points_at_real_schemes():
    known = json.loads((ROOT / "rules" / "discovery_known.json").read_text())
    ids = {s.id for s in all_schemes()}
    assert set(known["catalog"].values()) <= ids
    assert all(why for why in known["ignore"].values())


def test_workflow_daily_manual_and_minimal_permissions():
    wf = yaml.safe_load((ROOT / ".github" / "workflows" / "watch_sources.yml").read_text())
    on = wf.get("on", wf.get(True))  # YAML 1.1 reads a bare `on` as True
    assert on["schedule"] == [{"cron": "30 20 * * *"}] and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "write", "issues": "write"}
    text = (ROOT / ".github" / "workflows" / "watch_sources.yml").read_text()
    assert "secrets.GITHUB_TOKEN" in text and "GEMINI" not in text.upper().replace("NO GEMINI KEY", "")
    assert "python -m scripts.watch_sources" in text
    assert "steps.watch.outputs.commit == 'true'" in text
