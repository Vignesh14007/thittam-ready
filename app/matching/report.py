"""Run every Phase 3 check and build the report the page shows.

Nothing is stored. The report holds codes, document types, static texts and numbers only.
"""
from datetime import date

from app.matching.compare import check_dob, check_gender, check_names, make_docs
from app.matching.messages import FIXES, TITLES
from app.matching.validity import SchemeRules, check_expiry, check_missing
from app.web.texts import get_texts

STATUS_POINTS = {"pass": 1.0, "warn": 0.5, "fail": 0.0}


def readiness_score(items: list[dict]) -> int | None:
    """TEMPORARY score 0-100: pass = 1, warn = 0.5, fail = 0, averaged. Phase 5 will replace it."""
    scored = [i for i in items if i["status"] in STATUS_POINTS]
    return round(100 * sum(STATUS_POINTS[i["status"]] for i in scored) / len(scored)) if scored else None


def _add_texts(it: dict, lang: str) -> dict:
    lang = lang if lang in TITLES else "en"
    doc_names = get_texts(lang)["doc_types"]

    def name(label: str) -> str:  # "marksheet_2" -> "SSLC marksheet (2)"
        base, _, n = label.partition("_")
        return doc_names.get(base, base) + (f" ({n})" if n else "")

    doc = name(it.get("doc_type") or (it["docs"][0] if it["docs"] else ""))
    docs = " ↔ ".join(name(d) for d in it["docs"])
    fix = FIXES[lang].get(it["fix_key"]) if it["fix_key"] else None
    return {**it, "title": TITLES[lang][it["code"]].format(doc=doc, docs=docs), "fix": fix}


def run_checks(documents: list[dict], rules: SchemeRules | None = None, lang: str = "en",
               today: date | None = None) -> dict:
    """documents: [{"doc_type": ..., "fields": {...}}]. Without `rules`, missing/expiry checks are skipped."""
    docs = make_docs(documents)
    items: list[dict] = []
    skipped: list[dict] = []
    if rules:
        items += check_missing(docs, rules)
    items += check_names(docs) + check_dob(docs) + check_gender(docs)
    if rules:
        expiry_items, skipped = check_expiry(docs, rules, today)
        items += expiry_items
    order = {"fail": 0, "warn": 1, "pass": 2}  # problems first
    items.sort(key=lambda i: order[i["status"]])
    return {
        "scheme": rules.id if rules else None,
        "items": [_add_texts(i, lang) for i in items],
        "skipped": [_add_texts(s, lang) for s in skipped],
        "score": readiness_score(items),
        "score_is_temporary": True,
        "counts": {s: sum(i["status"] == s for i in items) for s in ("pass", "warn", "fail")},
    }
