"""Daily source watcher: "checked daily, approved by a human".

    python -m scripts.watch_sources            # check every source + discovery pages, write the status files
    python -m scripts.watch_sources --accept URL   # a human checked a reported change: accept the page as it is now

What it does (and never does):
1. For every active scheme, fetch each official source (*.gov.in only, our certificate bundle) and compare it with
   the saved copy in data/go_pdfs/. A page counts as CHANGED when a line of our saved copy is no longer in the live
   page (that is the text our rules quote). Scanned PDFs can't be compared as text without OCR, so for them the
   file's sha256 is compared with the one accepted earlier.
   Changed -> GitHub issue "Official page changed: <scheme> – <url>" with a short diff (max 40 lines); if an open
   issue with that title exists, a comment instead (only when the diff is new).
   It NEVER edits rules/*.yaml or data/go_pdfs/: a human reads the page, updates the saved copy and the rules.
2. A source that fails on 3 runs in a row -> issue "Source unreachable: <url>".
3. Discovery: a fixed list of department scheme-list pages. A scheme name/link that is not in our catalog, not in
   rules/discovery_known.json and not yet in rules/discovered.json -> issue "Possible new scheme: <title>" (with the
   command to draft it) and a new entry in rules/discovered.json. Nothing is ever removed from that file.
4. Writes rules/status.json. Prints commit=true|false (and writes it to $GITHUB_OUTPUT): true only when a status
   changed, the discovery list grew, or the last written status is a week old.

Only public government text is handled. No Gemini, no personal data. GitHub access: GITHUB_TOKEN +
GITHUB_REPOSITORY (set by GitHub Actions); without them it only prints what it would post (dry run).
"""
import argparse
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import string
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

from app.eligibility.engine import is_official_url
from app.rag.store import PAGE_BREAK, SOURCES_DIR, parse_source
from app.schemes.catalog import all_schemes
from scripts.fetch_official import FetchError, Fetched, fetch, html_to_text, is_scan

ROOT = Path(__file__).resolve().parent.parent
STATUS_PATH = ROOT / "rules" / "status.json"
DISCOVERED_PATH = ROOT / "rules" / "discovered.json"
KNOWN_PATH = ROOT / "rules" / "discovery_known.json"
UNREACHABLE_AFTER = 3   # failed runs in a row before an "unreachable" issue (the site warns from 3 days too)
MAX_DIFF_LINES = 40
WEEK = dt.timedelta(days=7)


# ---------- the fixed list of department scheme-list pages ----------

@dataclass(frozen=True)
class ListPage:
    url: str
    department_en: str
    department_ta: str
    # links: scheme pages are links whose path matches link_path (name = the nearest heading before the link,
    #        or the link text). headings: one page describes many schemes under bold headings (url = the page).
    mode: str
    link_path: str = ""
    keywords: str = ""  # only names/paths containing one of these words (regex) count as student schemes
    menus: bool = False  # read the site's menus too (on some sites the scheme list IS the menu)


SCHEME_WORDS = (r"scholar|scheme|concession|incentive|assistance|assistantship|waiver|reimbursement|stipend|"
                r"fellowship|voucher|laptop|text ?book|bus pass")

LIST_PAGES = (
    ListPage("https://bcw.tn.gov.in/sub_page/8", "BC, MBC & Minorities Welfare Department",
             "பிற்படுத்தப்பட்டோர், மிகப் பிற்படுத்தப்பட்டோர் மற்றும் சிறுபான்மையினர் நலத் துறை",
             "headings", keywords=SCHEME_WORDS),
    ListPage("https://tnadw.tn.gov.in/scholarships", "Adi Dravidar Welfare Department", "ஆதிதிராவிடர் நலத் துறை",
             "links", link_path=r"^/scholarships/[a-z0-9-]+/?$"),
    ListPage("https://tnsocialwelfare.tn.gov.in/en/schemes", "Social Welfare and Women Empowerment Department",
             "சமூக நலன் மற்றும் மகளிர் உரிமைத் துறை", "links", link_path=r"^/en/specilisations[a-z-]+/[a-z0-9-]+/?$",
             keywords=r"scholar|education|student|pudhumai|pudhalvan|girl.child", menus=True),
    # The DTE "schemes" menu has two pages, one for engineering and one for polytechnic students.
    ListPage("https://dte.tn.gov.in/schemes-engineering-students", "Directorate of Technical Education",
             "தொழில்நுட்பக் கல்வி இயக்ககம்", "headings", keywords=SCHEME_WORDS),
    ListPage("https://dte.tn.gov.in/schemes-polytechnic-students", "Directorate of Technical Education",
             "தொழில்நுட்பக் கல்வி இயக்ககம்", "headings", keywords=SCHEME_WORDS),
)


# ---------- text normalising + comparing ----------

_SAME = {"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", chr(0x200C): "", chr(0x200D): ""}


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    for a, b in _SAME.items():
        text = text.replace(a, b)
    # "exceed ₹2.50 lakh ." (a saved copy broke the line before the full stop) = "exceed ₹2.50 lakh."
    return re.sub(r" ([.,;:!?)])", r"\1", " ".join(text.split()))


def saved_lines(body: str) -> list[str]:
    return [line for raw in body.splitlines() if (line := norm(raw)) and line != PAGE_BREAK]


def _pdf_texts(raw: bytes) -> list[str] | None:
    """The PDF's text read two ways (plain + -layout, as saved copies use either). None for a scan."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp, "doc.pdf")
        path.write_bytes(raw)
        out = []
        for extra in ([], ["-layout"]):
            r = subprocess.run(["pdftotext", *extra, "-enc", "UTF-8", str(path), "-"], capture_output=True, timeout=300)
            if r.returncode != 0:
                raise FetchError("pdftotext failed")
            out.append(r.stdout.decode("utf-8", errors="replace"))
    return None if is_scan(out[0].split("\f")) else out


def live_texts(got: Fetched) -> list[str] | None:
    """The live page as text: one reading for a web page, two for a PDF (plain + layout). None for a scanned PDF
    (compared by file hash instead)."""
    if got.content.lstrip()[:5] == b"%PDF-":
        return _pdf_texts(got.content)
    if "html" in got.content_type or got.content.lstrip()[:1] == b"<":
        return [html_to_text(got.content)[1]]
    return [got.content.decode("utf-8", errors="replace")]


# A NEW line on a source page is reported only when it looks like a rule (general news / menus are ignored).
RULE_WORDS = re.compile(
    r"income|₹|\blakhs?\b|\bages?\b|%|\bmarks\b|percent|community|eligib|last date|deadline|"
    r"வருமான|வயது|சதவீத|மதிப்பெண்|தகுதி|கடைசி தேதி", re.I)


def _cap(lines: list[str]) -> list[str]:
    if len(lines) > MAX_DIFF_LINES:
        return lines[:MAX_DIFF_LINES - 1] + [f"… ({len(lines) - MAX_DIFF_LINES + 1} more lines not shown)"]
    return lines


def compare(saved_body: str, lives: list[str]) -> tuple[list[str], list[str]]:
    """(removed, new_rules), both [] when nothing that matters changed. Each list has at most MAX_DIFF_LINES lines.

    removed: every saved-copy line no longer in the live page ("- "), with the closest live line ("+ ").
    new_rules: live lines that are not in the saved copy AND contain a rule word (income, ₹, age, %, last date ...).
    For a PDF the reading (plain / layout) that best matches the saved copy is used for new lines."""
    hay = norm("\n".join(lives))
    saved = saved_lines(saved_body)
    missing = [line for line in saved if line not in hay]
    readings = [[n for raw in live.splitlines() if (n := norm(raw))] for live in lives]
    removed = []
    for line in missing:
        removed.append("- " + line)
        close = difflib.get_close_matches(line, [x for r in readings for x in r], n=1, cutoff=0.5)
        if close:
            removed.append("+ " + close[0])
    saved_hay = norm("\n".join(saved))
    new_per_reading = [[x for x in dict.fromkeys(r) if x not in saved_hay] for r in readings]
    best = min(new_per_reading, key=len) if new_per_reading else []
    new_rules = ["+ " + x for x in best if RULE_WORDS.search(x)]
    return _cap(removed), _cap(new_rules)


# ---------- GitHub issues ----------

class GitHub:
    """Open issues by exact title: create one, or comment on the open one with the same title."""

    def __init__(self, repo: str | None = None, token: str | None = None, client: httpx.Client | None = None):
        self.repo, self.token = repo, token  # both None = dry run (prints only)
        self.client = client
        self._open: dict[str, int] | None = None
        self.log: list[tuple[str, str]] = []   # (action, title) for the run summary

    @classmethod
    def from_env(cls) -> "GitHub":
        """GitHub Actions sets both. Locally (unset) it's a dry run."""
        return cls(os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN"))

    @property
    def live(self) -> bool:
        return bool(self.repo and self.token)

    def _http(self) -> httpx.Client:
        if self.client is None:
            self.client = httpx.Client(base_url="https://api.github.com", timeout=30, headers={
                "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "scheme-source-watcher"})
        return self.client

    def open_issues(self) -> dict[str, int]:
        if self._open is None:
            self._open = {}
            if self.live:
                page = 1
                while True:
                    r = self._http().get(f"/repos/{self.repo}/issues",
                                         params={"state": "open", "per_page": 100, "page": page})
                    r.raise_for_status()
                    batch = [i for i in r.json() if "pull_request" not in i]
                    self._open.update({i["title"]: i["number"] for i in batch})
                    if len(r.json()) < 100:
                        break
                    page += 1
        return self._open

    def report(self, title: str, body: str) -> str:
        """'created' | 'commented'."""
        number = self.open_issues().get(title)
        action = "commented" if number is not None else "created"
        self.log.append((action, title))
        if not self.live:
            print(f"[dry run] would have {action} issue: {title}\n{body}\n")
            if number is None:
                self.open_issues()[title] = -len(self.log)
            return action
        if number is not None:
            self._http().post(f"/repos/{self.repo}/issues/{number}/comments", json={"body": body}).raise_for_status()
        else:
            r = self._http().post(f"/repos/{self.repo}/issues", json={"title": title, "body": body,
                                                                       "labels": ["source-watch"]})
            if r.status_code == 422:  # the label doesn't exist yet: create the issue without it
                r = self._http().post(f"/repos/{self.repo}/issues", json={"title": title, "body": body})
            r.raise_for_status()
            self.open_issues()[title] = r.json()["number"]
        return action


# ---------- the sources of each scheme ----------

def scheme_sources(scheme) -> list[str]:
    """Every official URL the scheme's YAML cites (main sources + every quote's source_url)."""
    found: list[str] = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "source_url" and isinstance(v, str):
                    found.append(v)
                elif k == "sources" and isinstance(v, list) and all(isinstance(x, str) for x in v):
                    found.extend(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for x in node:
                walk(x)

    walk(scheme.model_dump(mode="json"))
    return [u for u in dict.fromkeys(found) if is_official_url(u)]


def saved_copies(folder: Path = SOURCES_DIR) -> dict[str, object]:
    out = {}
    for p in sorted(folder.glob("*.txt")):
        try:
            src = parse_source(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        out[src.source_url] = (p, src)
    return out


# ---------- discovery ----------

class _Links(HTMLParser):
    """(name, href) for every link, where name = the link text, or the nearest heading before it when the link text
    is generic ("View Full Details"); plus every bold heading as (text, None)."""
    HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6", "strong", "b"}

    def __init__(self, menus: bool = False):
        super().__init__(convert_charrefs=True)
        self.skip_tags = ("script", "style") if menus else ("nav", "header", "footer", "script", "style")
        self.items: list[tuple[str, str | None]] = []
        self.last_heading = ""
        self._tag: str | None = None
        self._text = ""
        self._href: str | None = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.skip_tags:
            self._skip += 1
        if tag in self.HEADINGS and self._href is None:
            self._tag, self._text = tag, ""
        if tag == "a":
            self._href, self._link_text = dict(attrs).get("href"), ""

    def handle_endtag(self, tag):
        if tag in self.skip_tags:
            self._skip = max(0, self._skip - 1)
        if tag == self._tag:
            text = " ".join(self._text.split())
            if text and not self._skip:
                self.last_heading = text
                self.items.append((text, None))
            self._tag = None
        if tag == "a" and self._href is not None:
            if not self._skip:
                self.items.append((" ".join(self._link_text.split()), self._href))
            self._href = None

    def handle_data(self, data):
        if self._tag:
            self._text += data
        if self._href is not None:
            self._link_text += data


GENERIC_LINK_TEXT = re.compile(r"^(view|read|more|details|click|know)\b", re.I)
NOT_A_NAME = re.compile(r"^(how to|conditions?|eligibility|documents?|funding|note|for \d|backward classes \()", re.I)


def _tidy(name: str) -> str:
    """"1. Pre-Matric Scholarship." -> "Pre-Matric Scholarship"; ALL CAPS -> Normal Capitals."""
    name = re.sub(r"^\d+\.\s*", "", " ".join(name.split())).rstrip(":.").strip()
    return string.capwords(name.lower()) if name.isupper() else name


def _clean_url(url: str) -> str:
    u = urlparse(url)
    return urlunparse((u.scheme, (u.hostname or "").removeprefix("www."), u.path.rstrip("/") or "/", "", u.query, ""))


def find_schemes_on(page: ListPage, raw: bytes) -> list[dict]:
    """[{name, url}] of the student schemes listed on one department page (official *.gov.in links only)."""
    p = _Links(page.menus)
    p.feed(raw.decode("utf-8", errors="replace"))
    words = re.compile(page.keywords, re.I) if page.keywords else None
    found: dict[str, dict] = {}
    heading_before = ""
    for text, href in p.items:
        if href is None:
            heading_before = text
            if page.mode == "headings":
                name = _tidy(text)
                if len(name) < 8 or NOT_A_NAME.match(name) or (words and not words.search(name)):
                    continue
                found.setdefault(norm(name).lower(), {"name": name, "url": page.url})
            continue
        if page.mode != "links":
            continue
        url = urljoin(page.url, href)
        if not is_official_url(url) or not re.match(page.link_path, urlparse(url).path):
            continue
        name = _tidy(heading_before if (not text or GENERIC_LINK_TEXT.match(text)) else text)
        if words and not (words.search(name) or words.search(urlparse(url).path)):
            continue
        found.setdefault(_clean_url(url), {"name": name, "url": url})
    return list(found.values())


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:50] or "scheme"


def discovery_key(item: dict, page: ListPage) -> str:
    """Links: the page URL. Headings (one page, many schemes): page URL + name."""
    if page.mode == "links":
        return _clean_url(item["url"])
    return _clean_url(item["url"]) + "#" + norm(item["name"]).lower()


def load_known(path: Path = KNOWN_PATH) -> dict:
    """Hand-kept: {"catalog": {key: scheme_id}, "ignore": {key: why}} - discovery items that ARE our schemes, or that
    are not schemes (keys as discovery_key gives them)."""
    if not path.exists():
        return {"catalog": {}, "ignore": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def draft_command(entry: dict) -> str:
    cmd = f'python -m scripts.draft_scheme --id {entry["id"]} --url "{entry["url"]}"'
    if entry.get("listed_on") == "headings":  # many schemes on one page: tell the drafter which one
        cmd += f' --about "{entry["name"]}"'
    return cmd


# ---------- one run ----------

@dataclass
class Run:
    today: dt.date
    fetcher: Callable[[str], Fetched] = fetch
    github: GitHub = field(default_factory=GitHub.from_env)
    schemes: list = field(default_factory=lambda: [s for s in all_schemes() if s.status == "active"])
    sources_dir: Path = SOURCES_DIR
    status_path: Path = STATUS_PATH
    discovered_path: Path = DISCOVERED_PATH
    known_path: Path = KNOWN_PATH
    list_pages: tuple = LIST_PAGES

    def _load(self, path: Path, empty):
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty

    def watch_sources(self, status: dict) -> None:
        saved = saved_copies(self.sources_dir)
        sources = status.setdefault("sources", {})
        users: dict[str, list] = {}
        for s in self.schemes:
            for url in scheme_sources(s):
                users.setdefault(url, []).append(s)
        for url, schemes in users.items():
            st = sources.setdefault(url, {"fail_streak": 0, "changed": False})
            try:
                got = self.fetcher(url)
                lives = live_texts(got)
            except (FetchError, httpx.HTTPError, OSError, subprocess.SubprocessError) as e:
                st["fail_streak"] = st.get("fail_streak", 0) + 1
                st["error"] = str(e)[:200]
                print(f"  unreachable ({st['fail_streak']}x): {url}")
                if st["fail_streak"] == UNREACHABLE_AFTER:
                    names = ", ".join(s.name_en for s in schemes)
                    self.github.report(f"Source unreachable: {url}",
                                       f"The official source {url} failed on {UNREACHABLE_AFTER} runs in a row.\n\n"
                                       f"Used by: {names}\nLast error: `{st['error']}`\n\nThe site now shows "
                                       "\"The official page changed recently. We're reviewing it.\" on these "
                                       "schemes. Nothing was hidden or edited.")
                continue
            st["fail_streak"] = 0
            st.pop("error", None)
            st["last_ok"] = self.today.isoformat()
            copy = saved.get(url)
            if copy is None:
                st["changed"] = False
                st["note"] = "no saved copy in data/go_pdfs: only reachability is checked"
                continue
            path, src = copy
            if lives is None or "OCR" in src.method:
                digest = hashlib.sha256(got.content).hexdigest()
                if "sha256" not in st:
                    st["sha256"] = digest  # first check: this file is the accepted one
                removed, new_rules = ([] if st["sha256"] == digest else [
                    "The PDF file changed. It is a scan, so we can't show a text diff: compare it with "
                    f"{path.name} by eye, then run: python -m scripts.watch_sources --accept \"{url}\""]), []
            else:
                removed, new_rules = compare(src.body, lives)
                if "rule_lines_seen" not in st:  # first check: rule-like lines already on the page are the start
                    st["rule_lines_seen"] = new_rules
                new_rules = [x for x in new_rules if x not in st["rule_lines_seen"]]
            st["changed"] = bool(removed or new_rules)
            if not st["changed"]:
                st.pop("reported", None)
                continue
            fingerprint = hashlib.sha256("\n".join(removed + ["--"] + new_rules).encode()).hexdigest()[:16]
            if st.get("reported") == fingerprint:
                continue  # this exact change was already reported
            st["reported"] = fingerprint
            parts = []
            if removed:
                parts.append(f"The live page no longer has some lines of our saved copy `data/go_pdfs/{path.name}` "
                             "(saved copy line → closest live line):\n\n```diff\n" + "\n".join(removed) + "\n```")
            if new_rules:
                parts.append("### New rule-like lines\n\nNew lines on the live page that mention income, age, marks, "
                             "community, eligibility or a date (other new text is ignored):\n\n```diff\n"
                             + "\n".join(new_rules) + "\n```")
            for s in schemes:
                self.github.report(
                    f"Official page changed: {s.name_en} – {url}",
                    "\n\n".join(parts) + f"\n\nWhat to do: read {url}, update the saved copy and `rules/{s.id}.yaml` "
                    "if a rule changed (new quotes, verified_on). If nothing needs to change, run "
                    f"`python -m scripts.watch_sources --accept \"{url}\"`. The watcher never edits rules. Until then "
                    "the site shows \"We're reviewing it\" on this scheme.")

    def scheme_status(self, status: dict) -> dict:
        old = status.get("schemes", {})
        out = dict(old)  # schemes that left the catalog keep their entry: nothing is deleted automatically
        for s in self.schemes:
            urls = scheme_sources(s)
            entries = [status["sources"].get(u, {}) for u in urls]
            ok = all(e.get("fail_streak", 0) == 0 for e in entries)
            out[s.id] = {
                "last_checked": self.today.isoformat() if ok else old.get(s.id, {}).get("last_checked"),
                "source_ok": ok,
                "changed_since_verified": any(e.get("changed") for e in entries),
                "unreachable_days": max([e.get("fail_streak", 0) for e in entries] or [0]),
            }
        return dict(sorted(out.items()))

    def discover(self, discovered: list[dict]) -> int:
        """Adds new entries (never removes any). Returns how many are new."""
        known = load_known(self.known_path)
        catalog_urls = {_clean_url(u) for s in self.schemes for u in scheme_sources(s)}
        catalog_ids = {s.id for s in self.schemes}
        seen = {d["key"] for d in discovered}
        ids = {d["id"] for d in discovered} | catalog_ids
        new = 0
        for page in self.list_pages:
            try:
                got = self.fetcher(page.url)
            except (FetchError, httpx.HTTPError, OSError) as e:
                print(f"  discovery page unreachable: {page.url} ({str(e)[:80]})")
                continue
            for item in find_schemes_on(page, got.content):
                key = discovery_key(item, page)
                if key in seen or key in known["catalog"] or key in known["ignore"]:
                    continue
                if page.mode == "links" and _clean_url(item["url"]) in catalog_urls:
                    continue  # a page our catalog already uses
                slug, n = _slug(item["name"]), 2
                while slug in ids:
                    slug, n = f"{_slug(item['name'])}_{n}", n + 1
                entry = {"id": slug, "key": key, "name": item["name"], "url": item["url"],
                         "department_en": page.department_en, "department_ta": page.department_ta,
                         "listed_on": page.mode, "list_page": page.url, "first_seen": self.today.isoformat()}
                discovered.append(entry)
                seen.add(key)
                ids.add(slug)
                new += 1
                self.github.report(
                    f"Possible new scheme: {item['name']}",
                    f"Found on {page.url} ({page.department_en}):\n\n- Name: {item['name']}\n- Official page: "
                    f"{item['url']}\n\nIt is now listed on /schemes under \"Also on official sites (not checked by "
                    f"us)\", with no rules. To add it properly, draft it locally and review it by hand "
                    f"(docs/ADDING_A_SCHEME.md):\n\n```\n{draft_command(entry)}\n```\n\nIf this is not a scheme or "
                    f"is one of ours, add its key to `rules/discovery_known.json`:\n`{key}`")
        return new

    def __call__(self) -> bool:
        """Run everything, write the files. Returns True when they should be committed."""
        old = self._load(self.status_path, {})
        status = json.loads(json.dumps(old))  # a copy to update
        status.setdefault("sources", {})
        self.watch_sources(status)
        status["schemes"] = self.scheme_status(status)
        discovered = self._load(self.discovered_path, [])
        before = len(discovered)
        self.discover(discovered)

        def important(s: dict) -> str:
            schemes = {k: {kk: vv for kk, vv in v.items() if kk != "last_checked"}
                       for k, v in s.get("schemes", {}).items()}
            sources = {k: {kk: vv for kk, vv in v.items() if kk not in ("last_ok", "error")}
                       for k, v in s.get("sources", {}).items()}
            return json.dumps([schemes, sources], sort_keys=True)

        last = old.get("last_written")
        week_old = not last or self.today - dt.date.fromisoformat(last) >= WEEK
        commit = important(old) != important(status) or len(discovered) != before or week_old
        if commit:
            status["last_written"] = self.today.isoformat()
        status = {"generated_by": "scripts/watch_sources.py (do not edit by hand)",
                  "last_run": self.today.isoformat(), **{k: v for k, v in status.items()
                                                         if k not in ("generated_by", "last_run")}}
        self.status_path.write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        self.discovered_path.write_text(json.dumps(discovered, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return commit


def accept(url: str, today: dt.date, fetcher=fetch, status_path: Path = STATUS_PATH) -> None:
    """A human checked a reported change and found nothing to update: the page as it is now becomes the accepted
    one (a scanned PDF's new file, or new rule-like lines that are not rules)."""
    status = json.loads(status_path.read_text(encoding="utf-8"))
    st = status["sources"][url]
    got = fetcher(url)
    copy = saved_copies().get(url)
    lives = live_texts(got) if got.content.lstrip()[:5] != b"%PDF-" or "OCR" not in (copy[1].method if copy else "") \
        else None
    if lives is None:
        st["sha256"] = hashlib.sha256(got.content).hexdigest()
    elif copy is not None:
        st["rule_lines_seen"] = compare(copy[1].body, lives)[1]
    st["changed"] = False
    st.pop("reported", None)
    keep_dates = {sid: s.get("last_checked") for sid, s in status.get("schemes", {}).items()}
    status["schemes"] = Run(today=today, fetcher=fetcher).scheme_status(status)
    for sid, s in status["schemes"].items():  # accepting is not a check: keep the dates of the last real check
        s["last_checked"] = keep_dates.get(sid, s["last_checked"])
    status_path.write_text(json.dumps(status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"accepted the current page of {url}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--accept", metavar="URL", help="accept a source's current page after a human checked it")
    args = ap.parse_args()
    today = dt.date.today()
    if args.accept:
        accept(args.accept, today)
        return
    run = Run(today=today)
    commit = run()
    print(f"issues: {run.github.log or 'none'}")
    print(f"commit={'true' if commit else 'false'}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"commit={'true' if commit else 'false'}\n")


if __name__ == "__main__":
    main()
