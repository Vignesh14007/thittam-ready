"""Scheme finder ("I don't know my scheme"): which document-check schemes suit this student, and which questions
are worth asking.

Input: the profile from the CONFIRMED documents (gender <- Aadhaar, community <- community certificate,
annual income <- income certificate) plus the answers to the questions. Both arrive with the request and are
never stored or logged (see POST /api/suitable).

Questions: a question is asked only when one of its answers would change at least one scheme from "unknown"
to a decision (or would settle a missing detail), ranked by how many schemes it affects, at most 5, and the
course level always first. Already answered questions that still matter stay on the list, so they don't jump.

Only browse_and_check schemes are evaluated. browse_only schemes (school students under 18) appear only on
the browse pages.
"""
from app.eligibility.engine import FOLLOW_UPS, check_eligibility, normalise
from app.eligibility.messages import RESULTS, TITLES
from app.schemes.catalog import all_schemes, checkable_documents, to_engine
from app.schemes.profile_fields import PROFILE_FIELDS
from app.schemes.schema import Scheme
from app.schemes.status import applications_closed, under_review

MAX_QUESTIONS = 5
# The page's course levels (texts.py "course_levels"), the same codes as the rules' student levels.
COURSE_LEVELS = ("class_11_12", "iti", "diploma", "ug", "pg")
# Questions the page can ask, in a fixed order (ties keep this order). Each has a question text in texts.py.
# gender / community / income are NOT here: they come from the confirmed documents only.
QUESTION_VALUES: dict[str, tuple] = {
    "course_level": COURSE_LEVELS,
    "govt_school_6_12": PROFILE_FIELDS["govt_school_6_12"].values,
    "college_type": PROFILE_FIELDS["college_type"].values,
    "ug_course": PROFILE_FIELDS["ug_course"].values,
    "seat_quota": PROFILE_FIELDS["seat_quota"].values,
    "first_graduate": PROFILE_FIELDS["first_graduate"].values,
    "hostel_type": PROFILE_FIELDS["hostel_type"].values,
    "medium_of_instruction": PROFILE_FIELDS["medium_of_instruction"].values,
    "admitted_via_counselling": PROFILE_FIELDS["admitted_via_counselling"].values,
    "course_stream": PROFILE_FIELDS["course_stream"].values,
    "christian_adi_dravidar": PROFILE_FIELDS["christian_adi_dravidar"].values,
}
QUESTIONS = tuple(QUESTION_VALUES)
CATEGORY_ORDER = ("likely", "possible", "not_eligible")


def checkable_schemes() -> list[Scheme]:
    return [s for s in all_schemes() if s.status == "active" and s.mode == "browse_and_check"]


def _missing_details(result: dict) -> int:
    return sum(1 for c in result["conditions"] if c["result"] == "unknown" and c["reason"] == "answer_missing")


def _useful_for(engine: dict, answers: dict, field: str) -> bool:
    """Would some answer to `field` turn this scheme's "unknown" into a decision, or settle a missing detail?"""
    base = {**answers, field: None}
    before = check_eligibility(engine, base)
    if before["result"] != "unknown":
        return False  # already decided (e.g. not eligible by gender): no question can help
    missing = _missing_details(before)
    for value in QUESTION_VALUES[field]:
        after = check_eligibility(engine, {**base, field: value})
        if after["result"] != "unknown" or _missing_details(after) < missing:
            return True
    return False


def _relevant(field: str, profile: dict) -> bool:
    """Follow-up questions only when their parent answer makes them matter (Christian AD only with BC)."""
    if field in FOLLOW_UPS:
        parent, needed = FOLLOW_UPS[field]
        return profile.get(parent) == needed
    return True


def questions(profile: dict, engines: list[dict] | None = None) -> list[str]:
    """The questions to show, best first: course level, then answered ones that still matter, then new ones."""
    engines = engines if engines is not None else [to_engine(s) for s in checkable_schemes()]
    a = normalise(profile)
    counts = {}
    for field in QUESTIONS[1:]:
        if not _relevant(field, a):
            continue
        n = sum(_useful_for(e, a, field) for e in engines)
        if n:
            counts[field] = n
    by_count = sorted(counts, key=lambda f: (-counts[f], QUESTIONS.index(f)))
    answered = [f for f in by_count if a.get(f) is not None]
    new = [f for f in by_count if a.get(f) is None]
    return (["course_level"] + answered + new)[:MAX_QUESTIONS]


def _category(result: dict) -> str:
    if result["result"] == "eligible":
        return "likely"
    if result["result"] == "not_eligible":
        return "not_eligible"
    if any(c.get("reason") == "not_covered" for c in result.get("conditions", [])):
        return "not_eligible"  # a course level the scheme's rules don't cover (e.g. Class 11 for a college scheme)
    return "possible"


def _reasons(result: dict) -> list[dict]:
    """Why a scheme doesn't fit: the failed rules as codes + static EN/TA words (never the user's values)."""
    failed = [c for c in result["conditions"] if c["result"] == "not_eligible" or c.get("reason") == "not_covered"]
    return [{"code": c["code"],
             "text": {lang: f"{TITLES[lang].get(c['code'], c['code'])}: {RESULTS[lang]['not_eligible']}"
                      for lang in ("en", "ta")},
             "source_url": (c.get("citation") or {}).get("source_url")} for c in failed]


def find_schemes(profile: dict, uploaded: set[str]) -> dict:
    """{questions, ready, likely, possible, not_eligible}. Codes, counts and static texts only.

    ready = the course level is answered (before that every scheme is "unknown", so no list is shown).
    Ranking inside each group: closed for this year last; then fewest "to confirm" conditions, then fewest documents
    still to add, then name.
    """
    schemes = checkable_schemes()
    engines = [to_engine(s) for s in schemes]
    asked = questions(profile, engines)
    # Answers to questions that are not shown are ignored, so every answer used is one the student can see.
    used = {k: v for k, v in profile.items() if k in ("gender", "community", "annual_income") or k in asked}
    groups: dict[str, list] = {c: [] for c in CATEGORY_ORDER}
    for s, engine in zip(schemes, engines):
        result = check_eligibility(engine, used)
        missing = [d for d in checkable_documents(s) if d not in uploaded]
        groups[_category(result)].append({
            "id": s.id, "name": {"en": s.name_en, "ta": s.name_ta},
            "met": sum(c["result"] == "eligible" for c in result["conditions"]),
            "to_confirm": sum(c["result"] == "unknown" for c in result["conditions"]),
            "missing_docs": missing,
            "reasons": _reasons(result) if _category(result) == "not_eligible" else [],
            # From the daily source watcher / the official deadline: shown on the card, never hidden.
            "under_review": under_review(s.id),
            "closed": applications_closed(s),
            "_rank": (applications_closed(s), sum(c["result"] == "unknown" for c in result["conditions"]),
                      len(missing), s.name_en),
        })
    for items in groups.values():
        items.sort(key=lambda x: x["_rank"])
        for x in items:
            del x["_rank"]
    return {"questions": asked, "ready": normalise(used)["course_level"] is not None, **groups}
