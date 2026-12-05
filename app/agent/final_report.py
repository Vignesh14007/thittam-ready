"""Phase 5: the final readiness report = document checks (Phase 3) + eligibility (Phase 4).

Nothing is stored. Like the earlier reports, the output holds only codes, document types, static
EN/TA texts, official links and numbers: never a name, date or any value the user typed.
"""
from datetime import date

from app.eligibility.engine import is_official_url
from app.eligibility.messages import CONFIRM, condition_text
from app.matching.report import add_texts
from app.matching.validity import SchemeRules

LANGS = ("en", "ta")

# ---------- readiness score ----------
# Formula (0-100):
#   start at 100
#   - 25 for every ❌ document problem (status "fail": name/DOB/gender mismatch, missing or expired certificate)
#   - 10 for every ⚠️ document problem (status "warn": small name difference, empty detail, year-only DOB ...)
#     -> one ❌ always costs more than one ⚠️ (25 > 10)
#   - 0 for every "To confirm" item (eligibility rule we could not decide, check skipped because the official
#     value is not confirmed): it is not the student's fault, so it doesn't lower the score; it is listed instead
#   never below 0.
#   If ANY official eligibility rule says "not eligible", the score is 0: perfect documents can't fix that,
#   and the page shows a "Not eligible for this scheme" banner with the reason instead.
FAIL_PENALTY = 25
WARN_PENALTY = 10


def readiness_score(doc_items: list[dict], not_eligible: bool) -> int:
    if not_eligible:
        return 0
    fails = sum(i["status"] == "fail" for i in doc_items)
    warns = sum(i["status"] == "warn" for i in doc_items)
    return max(0, 100 - FAIL_PENALTY * fails - WARN_PENALTY * warns)


def overall_status(doc_items: list[dict], eligibility: dict, to_confirm: list[dict]) -> str:
    """The one-word summary, worst first: not_eligible > fix_needed > check_needed > to_confirm > ready."""
    if any(c["result"] == "not_eligible" for c in eligibility["conditions"]):
        return "not_eligible"
    if any(i["status"] == "fail" for i in doc_items):
        return "fix_needed"
    if any(i["status"] == "warn" for i in doc_items):
        return "check_needed"
    return "to_confirm" if to_confirm else "ready"


# ---------- fix plan ----------

def _both(fn) -> dict:
    """{"en": fn("en"), "ta": fn("ta")}: every step carries both languages (handy at an e-Sevai counter)."""
    return {lang: fn(lang) for lang in LANGS}


def _doc_step(it: dict, priority: str, source_url: str | None) -> dict:
    texts = _both(lambda lang: add_texts(it, lang))
    return {"priority": priority, "kind": "document", "code": it["code"], "docs": it["docs"], "idx": it["idx"],
            "title": {lang: texts[lang]["title"] for lang in LANGS},
            "fix": {lang: texts[lang]["fix"] or CONFIRM[lang] for lang in LANGS},
            "source_url": source_url}


def _elig_step(cond: dict, priority: str, scheme_url: str | None) -> dict:
    texts = _both(lambda lang: condition_text(cond, lang))
    citation = cond.get("citation") or {}
    return {"priority": priority, "kind": "eligibility", "code": cond["code"], "docs": [], "idx": [],
            "title": {lang: f"{texts[lang]['title']}: {texts[lang]['text']}" for lang in LANGS},
            "fix": {lang: texts[lang]["help"] or CONFIRM[lang] for lang in LANGS},
            "source_url": citation.get("source_url") or scheme_url,
            "source_quote": citation.get("source_quote")}


def fix_plan(doc_items: list[dict], skipped: list[dict], eligibility: dict, scheme_url: str | None) -> list[dict]:
    """Steps ordered by priority: every ❌ first, then every ⚠️, then "To confirm" (unknown / not checked).
    Inside one priority the order of the checks is kept (stable)."""
    fails = [_doc_step(i, "fail", scheme_url) for i in doc_items if i["status"] == "fail"]
    warns = [_doc_step(i, "warn", scheme_url) for i in doc_items if i["status"] == "warn"]
    confirm = ([_elig_step(c, "confirm", scheme_url) for c in eligibility["conditions"] if c["result"] == "unknown"]
               + [_doc_step(s, "confirm", scheme_url) for s in skipped])
    return fails + warns + confirm


# ---------- deadline (for the "Add to calendar" button) ----------

def official_deadline(scheme: dict) -> dict | None:
    """The scheme's last date, ONLY if the rule file has one from an official source. Else None (button hidden).

    YAML: deadline: {date: 2027-01-31, source_url: https://....gov.in/..., source_quote: "..."}
    No rule file has one yet: no official last date was found (we never guess a date).
    """
    d = scheme.get("deadline")
    if not isinstance(d, dict) or not is_official_url(d.get("source_url", "")) or not d.get("source_quote"):
        return None
    try:
        when = date.fromisoformat(str(d.get("date")))
    except ValueError:
        return None
    return {"date": when.isoformat(), "source_url": d["source_url"],
            "title": {"en": scheme.get("name_en", scheme["id"]), "ta": scheme.get("name_ta", scheme["id"])}}


# ---------- the whole report ----------

def build_report(rules: SchemeRules, scheme: dict, doc_items: list[dict], skipped: list[dict],
                 eligibility: dict, explanation: dict | None) -> dict:
    scheme_url = rules.source or scheme.get("source")
    not_eligible = [c for c in eligibility["conditions"] if c["result"] == "not_eligible"]
    steps = fix_plan(doc_items, skipped, eligibility, scheme_url)
    to_confirm = [s for s in steps if s["priority"] == "confirm"]
    ok = ([{"title": {lang: add_texts(i, lang)["title"] for lang in LANGS}} for i in doc_items if i["status"] == "pass"]
          + [{"title": _elig_step(c, "ok", scheme_url)["title"]}
             for c in eligibility["conditions"] if c["result"] == "eligible"])
    return {
        "scheme": scheme["id"],
        "scheme_name": {"en": scheme.get("name_en", scheme["id"]), "ta": scheme.get("name_ta", scheme["id"])},
        "status": overall_status(doc_items, eligibility, to_confirm),
        "score": readiness_score(doc_items, bool(not_eligible)),
        "not_eligible": [_elig_step(c, "not_eligible", scheme_url) for c in not_eligible],
        "steps": steps,
        "ok": ok,
        "counts": {"fail": sum(s["priority"] == "fail" for s in steps),
                   "warn": sum(s["priority"] == "warn" for s in steps),
                   "confirm": len(to_confirm), "ok": len(ok)},
        "eligibility": {"result": eligibility["result"], "version": eligibility["version"]},
        "explanation": explanation,
        "deadline": official_deadline(scheme),
        "source_url": scheme_url,
    }
