"""What the daily source watcher found (rules/status.json, rules/discovered.json), for the website.

Both files are written by scripts/watch_sources.py. The site only READS them and never hides a scheme because
of them: a changed or unreachable source shows a "we're reviewing it" banner; a passed official deadline shows
an "Applications closed for this year" badge. Discovered schemes are links to official pages only: they have no
rules, so they never reach the finder or a report.
"""
import datetime as dt
import json
from pathlib import Path

from app.eligibility.engine import is_official_url

RULES_DIR = Path(__file__).resolve().parent.parent.parent / "rules"
STATUS_PATH = RULES_DIR / "status.json"
DISCOVERED_PATH = RULES_DIR / "discovered.json"
REVIEW_AFTER_DAYS = 3  # unreachable this many days in a row -> the "we're reviewing it" banner

_cache: dict[Path, tuple[tuple[int, int], object]] = {}


def _read(path: Path, empty):
    """The file's JSON, re-read only when it changes. A missing or broken file counts as empty."""
    try:
        st = path.stat()
    except OSError:
        return empty
    mtime = (st.st_mtime_ns, st.st_size)
    hit = _cache.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = empty
    _cache[path] = (mtime, data)
    return data


def scheme_status(scheme_id: str, path: Path | None = None) -> dict:
    data = _read(path or STATUS_PATH, {})
    entry = data.get("schemes", {}).get(scheme_id) if isinstance(data, dict) else None
    return entry if isinstance(entry, dict) else {}


def under_review(scheme_id: str, path: Path | None = None) -> bool:
    """The official page changed since we verified it, or has been unreachable for 3+ days."""
    s = scheme_status(scheme_id, path)
    return bool(s.get("changed_since_verified")) or int(s.get("unreachable_days") or 0) >= REVIEW_AFTER_DAYS


def checked_date(scheme, path: Path | None = None) -> dict:
    """{"kind": "checked", "date"} once the daily watcher has read all the scheme's official sources; before its
    first run {"kind": "verified", "date": catalog_verified_on} (the day a human checked the rules)."""
    value = scheme_status(scheme.id, path).get("last_checked")
    try:
        return {"kind": "checked", "date": dt.date.fromisoformat(value).isoformat()}
    except (TypeError, ValueError):
        return {"kind": "verified", "date": scheme.catalog_verified_on.isoformat()}


def applications_closed(scheme, today: dt.date | None = None) -> bool:
    """Only from an official deadline in the rule file (we never guess a date)."""
    return scheme.deadline is not None and scheme.deadline.date < (today or dt.date.today())


def discovered(catalog: list, path: Path | None = None) -> list[dict]:
    """Discovered schemes to list as links: official *.gov.in URLs only, never one of our catalog schemes."""
    data = _read(path or DISCOVERED_PATH, [])
    ids = {s.id for s in catalog}
    urls = {u.rstrip("/") for s in catalog for u in s.sources}
    out = []
    for d in data if isinstance(data, list) else []:
        if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and d.get(k) for k in
                                              ("id", "name", "url", "department_en", "department_ta")):
            continue
        if not is_official_url(d["url"]) or d["id"] in ids or d["url"].rstrip("/") in urls:
            continue
        out.append(d)
    return sorted(out, key=lambda d: (d["department_en"], d["name"].lower()))
