"""The one-line summary at the top of "What this means", e.g.
"You look eligible for 2 of 3 schemes · 1 scheme to confirm · Your documents look consistent".

Deterministic: built only from the report's own results (eligibility outcomes + document checks), never from
Gemini. Static EN + TA texts from app/web/texts.py ("summary"). Holds no personal value, only counts.
"""
from app.web.texts import TEXTS

LANGS = ("en", "ta")
# Document problems = the name / DOB / gender checks between documents (incl. the grouped "odd one out").
# Missing or expired documents depend on the scheme, so each scheme section lists those itself.
COMPARE_PREFIXES = ("name_", "dob_", "gender_")


def document_problems(doc_items: list[dict]) -> int:
    return sum(1 for i in doc_items if i["status"] in ("fail", "warn") and i["code"].startswith(COMPARE_PREFIXES))


def _count(t: dict, key: str, n: int) -> str:
    return t[key + "_one"] if n == 1 else t[key + "_n"].replace("{n}", str(n))


def _eligibility_part(t: dict, results: list[str], unknown_rules: int) -> str:
    n = len(results)
    e, u, x = (sum(r == k for r in results) for k in ("eligible", "unknown", "not_eligible"))
    if n == 1:  # one scheme: say how many rules are still to confirm
        if e:
            return t["all_one"]
        if x:
            return t["none_one"]
        return t["maybe_one"] + (" · " + _count(t, "rules_confirm", unknown_rules) if unknown_rules else "")
    if e == n:
        return t["all_n"].replace("{n}", str(n))
    if x == n:
        return t["none_n"].replace("{n}", str(n))
    head = (t["some_one"] if e == 1 else t["some_n"].replace("{e}", str(e))).replace("{n}", str(n)) if e \
        else t["none_yet"]
    return head + (" · " + _count(t, "schemes_confirm", u) if u else "")


def summary_line(eligibility: list[dict], doc_items: list[dict]) -> dict:
    """{en, ta}. eligibility = the engine result of each scheme in the report (1-3)."""
    results = [r["result"] for r in eligibility]
    unknown_rules = sum(c["result"] == "unknown" for r in eligibility for c in r["conditions"])
    problems = document_problems(doc_items)
    out = {}
    for lang in LANGS:
        t = TEXTS[lang]["summary"]
        docs = t["docs_ok"] if problems == 0 else _count(t, "docs_problem", problems)
        out[lang] = _eligibility_part(t, results, unknown_rules) + " · " + docs
    return out
