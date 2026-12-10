"""Eligibility rule engine (Phase 4).

Reads the `versions` in rules/*.yaml and checks the user's answers against each condition.
Every condition gives {code, result, reason, citation}:

  result = eligible | not_eligible | unknown
  reason = why it is unknown: needs_confirmation (official sources unclear / disagree),
           answer_missing (we don't have this detail), not_asked (we don't ask this yet),
           needs_more_detail (above a limit that only some courses have), not_covered (no rule for this course level)

Rules: a condition with status `needs_confirmation` is ALWAYS unknown. We never guess.
Sources must be official government sites (*.gov.in, which includes *.tn.gov.in).
A number whose only source is OCR of a scanned G.O. can't be `verified`, unless the same number is in a
typed official text (`also_in`). OCR can misread digits.
The output holds codes and public rule text only, never the user's own answers.
"""
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

import re

import yaml

from app.schemes.profile_fields import STUDENT_LEVELS

RULES_DIR = Path(__file__).resolve().parent.parent.parent / "rules"

STATUSES = ("verified", "needs_confirmation")
SOURCE_TYPES = ("typed", "scanned_ocr")  # typed = web page / PDF with real text; scanned_ocr = we OCR'd a scan
CHECKS = ("one_of", "max", "max_else_unknown", "no_limit", "not_offered", "not_asked")
NUMBER_CHECKS = ("max", "max_else_unknown")
COURSE_LEVELS = STUDENT_LEVELS  # the page still asks only class_11_12 / diploma / ug / pg
ANSWER_FIELDS = ("course_level", "govt_school_6_12", "college_type", "first_graduate", "ug_course", "seat_quota",
                 "gender", "community", "annual_income",
                 # Milestone 2: read by the engine; the page doesn't ask them yet (missing -> "unknown")
                 "school_type", "class_number", "medium_of_instruction", "hostel_type",
                 "admitted_via_counselling", "course_stream", "christian_adi_dravidar")
# Follow-up questions: kept only when their parent answer makes them relevant (the page shows them only then).
FOLLOW_UPS = {"ug_course": ("course_level", "ug"), "seat_quota": ("college_type", "self_financing"),
              "christian_adi_dravidar": ("community", "BC")}
REQUIRED_KEYS = ("code", "field", "check", "value", "source_url", "source_quote", "source_type", "verified_on",
                 "status")


def is_official_url(url: str) -> bool:
    """Only government sites: gov.in and its sub-domains (bcw.tn.gov.in, tnadw.tn.gov.in, ...)."""
    u = urlparse(str(url))
    host = (u.hostname or "").lower()
    return u.scheme in ("http", "https") and (host == "gov.in" or host.endswith(".gov.in"))


_LAKH = re.compile(r"(\d+(?:\.\d+)?)\s*(?:lakhs?|இலட்ச|லட்ச)", re.IGNORECASE)
_DIGITS = re.compile(r"\d[\d,]*")


def mentions_number(text: str, n: int) -> bool:
    """Does the text state this rupee amount? '2.50 lakh', 'Rs.2,50,000/-' and '250000' all mean 250000."""
    t = str(text).replace("Rs.", " ").replace("₹", " ")
    if any(round(float(m.group(1)) * 100_000) == n for m in _LAKH.finditer(t)):
        return True
    return any(d.replace(",", "").isdigit() and int(d.replace(",", "")) == n for d in _DIGITS.findall(t))


# ---------- loading + validating the YAML ----------

def _validate(scheme_id: str, cond: dict) -> None:
    where = f"{scheme_id}: condition {cond.get('code')!r}"
    missing = [k for k in REQUIRED_KEYS if k not in cond]
    if missing:
        raise ValueError(f"{where}: missing {missing}")
    if cond["status"] not in STATUSES:
        raise ValueError(f"{where}: status must be one of {STATUSES}")
    if cond["check"] not in CHECKS:
        raise ValueError(f"{where}: unknown check {cond['check']!r}")
    if not is_official_url(cond["source_url"]):
        raise ValueError(f"{where}: source_url is not an official site")
    if cond["source_type"] not in SOURCE_TYPES:
        raise ValueError(f"{where}: source_type must be one of {SOURCE_TYPES}")
    also = cond.get("also_in")
    if also is not None:
        if not (is_official_url(also.get("source_url", "")) and str(also.get("source_quote", "")).strip()
                and also.get("source_type") in SOURCE_TYPES):
            raise ValueError(f"{where}: also_in needs an official source_url, source_quote and source_type")
    if bool(cond.get("depends_en")) != bool(cond.get("depends_ta")):
        raise ValueError(f"{where}: depends_en and depends_ta go together (English + Tamil)")
    if not str(cond["source_quote"]).strip():
        raise ValueError(f"{where}: empty source_quote")
    for key in ("when", "unless"):
        if not set(cond.get(key) or {}) <= set(ANSWER_FIELDS):
            raise ValueError(f"{where}: {key} uses an unknown field")
    if cond["status"] == "verified":  # a verified rule must have a usable value
        if cond["check"] == "one_of" and not cond["value"]:
            raise ValueError(f"{where}: verified one_of needs a list of values")
        if cond["check"] in NUMBER_CHECKS and not isinstance(cond["value"], int):
            raise ValueError(f"{where}: verified max needs a number")
        if cond["check"] in NUMBER_CHECKS and cond["source_type"] == "scanned_ocr" and not (
                also and also["source_type"] == "typed" and mentions_number(also["source_quote"], cond["value"])):
            raise ValueError(f"{where}: a number read only by OCR must stay needs_confirmation "
                             "(or add also_in: a typed official text with the same number)")
        if cond["check"] in ("one_of", *NUMBER_CHECKS) and cond["field"] not in ANSWER_FIELDS:
            raise ValueError(f"{where}: unknown field {cond['field']!r}")


def _validate_deadline(scheme_id: str, d) -> None:
    """Optional `deadline: {date, source_url, source_quote}`: only an official last date, never a guess."""
    if not (isinstance(d, dict) and isinstance(d.get("date"), date) and is_official_url(d.get("source_url", ""))
            and str(d.get("source_quote", "")).strip()):
        raise ValueError(f"{scheme_id}: deadline needs a date (YYYY-MM-DD), an official source_url and source_quote")


def validate_scheme(data: dict, where: str) -> dict:
    """The engine's own safety checks on one scheme in the engine's shape (`versions` / `course_levels`).
    The catalog (app/schemes/catalog.py) runs these on every scheme file too."""
    if "deadline" in data:
        _validate_deadline(data["id"], data["deadline"])
    for version in data.get("versions") or []:
        if not set(version.get("course_levels") or ()) <= set(COURSE_LEVELS):
            raise ValueError(f"{where}: version {version.get('id')!r} has an unknown course level")
        for cond in version.get("conditions") or []:
            _validate(data["id"], cond)
    return data


def load_scheme(path: Path) -> dict:
    """One file already in the engine's shape (tests use this; real scheme files go through the catalog)."""
    return validate_scheme(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, path.name)


def load_schemes(rules_dir: Path = RULES_DIR) -> dict[str, dict]:
    """Every scheme file in rules_dir (catalog v2 format), turned into the engine's shape."""
    from app.schemes.catalog import load_catalog, to_engine  # here, because the catalog imports this module
    return {sid: to_engine(s) for sid, s in load_catalog(rules_dir).items()}


@lru_cache
def default_schemes() -> dict[str, dict]:
    """The project's rules/ folder, read once."""
    return load_schemes()


# ---------- checking ----------

def _citation(cond: dict) -> dict:
    out = {"source_url": cond["source_url"], "source_quote": cond["source_quote"],
           "source_type": cond["source_type"], "verified_on": str(cond["verified_on"]), "status": cond["status"]}
    if cond.get("also_in"):
        out["also_in"] = {k: cond["also_in"][k] for k in ("source_url", "source_quote", "source_type")}
    if cond.get("conflict"):
        out["conflict"] = " ".join(str(cond["conflict"]).split())
    return out


def _result(cond: dict, result: str, reason: str | None = None) -> dict:
    out = {"code": cond["code"], "result": result, "reason": reason, "citation": _citation(cond)}
    if result == "unknown" and cond.get("depends_en"):  # public rule text: what the answer depends on
        out["depends"] = {"en": " ".join(cond["depends_en"].split()), "ta": " ".join(cond["depends_ta"].split())}
    return out


def _applies(cond: dict, answers: dict) -> bool | None:
    """True / False, or None when an answer it depends on is missing (then we can't tell).
    A `null` in the YAML list (e.g. `ug_course: [null]`) means "this question was not answered".
    Follow-up questions (FOLLOW_UPS) always have their own `[null]` rule, so a rule for an answered
    follow-up is simply skipped while it is unanswered."""
    for key, want in (("when", True), ("unless", False)):
        for field, values in (cond.get(key) or {}).items():
            if answers.get(field) is None and None not in values:
                if field in FOLLOW_UPS:
                    return False
                return None
            if (answers.get(field) in values) != want:
                return False
    return True


def check_condition(cond: dict, answers: dict) -> dict:
    if cond["status"] == "needs_confirmation":
        return _result(cond, "unknown", "needs_confirmation")  # never a guess
    check = cond["check"]
    if check == "not_offered":
        return _result(cond, "not_eligible")
    if check == "no_limit":
        return _result(cond, "eligible")
    if check == "not_asked":
        return _result(cond, "unknown", "not_asked")
    answer = answers.get(cond["field"])
    if answer is None:
        return _result(cond, "unknown", "answer_missing")
    if check == "one_of":
        ok = answer in cond["value"]
    else:  # max / max_else_unknown
        ok = int(answer) <= cond["value"]
        if not ok and check == "max_else_unknown":  # above this limit only some courses qualify
            return _result(cond, "unknown", "needs_more_detail")
    return _result(cond, "eligible" if ok else "not_eligible")


def normalise(answers: dict) -> dict:
    """Same spelling as the rule files: community 'bc' -> 'BC', gender 'Female' -> 'female', income '2,00,000' -> 200000."""
    out = {k: answers.get(k) for k in ANSWER_FIELDS}
    for k, v in out.items():
        if isinstance(v, str):
            v = v.strip()
            out[k] = v or None
    if out["community"]:
        out["community"] = out["community"].upper()
    if out["gender"]:
        out["gender"] = out["gender"].lower()
    if isinstance(out["first_graduate"], bool):
        out["first_graduate"] = "yes" if out["first_graduate"] else "no"
    for field, (parent, needed) in FOLLOW_UPS.items():  # e.g. no "4-year course" answer for a diploma student
        if out[parent] != needed:
            out[field] = None
    if isinstance(out["class_number"], str):  # "9" -> 9 (the rule files use whole numbers)
        out["class_number"] = int(out["class_number"]) if out["class_number"].isdigit() else None
    for key in ("school_type", "medium_of_instruction", "hostel_type", "admitted_via_counselling", "course_stream",
                "christian_adi_dravidar"):
        if out[key]:
            out[key] = out[key].lower()
    income = out["annual_income"]
    if isinstance(income, str):
        digits = "".join(c for c in income if c.isdigit())
        out["annual_income"] = int(digits) if digits else None
    return out


def overall(results: list[dict]) -> str:
    found = {r["result"] for r in results}
    return "not_eligible" if "not_eligible" in found else "unknown" if "unknown" in found or not results else "eligible"


def check_eligibility(scheme: dict, answers: dict) -> dict:
    """{scheme, version, result, conditions}. `answers` never appear in the output."""
    a = normalise(answers)
    level = a["course_level"]
    out = {"scheme": scheme["id"], "version": None}
    if level is None:
        return {**out, "result": "unknown", "conditions": [
            {"code": "course_level", "result": "unknown", "reason": "answer_missing", "citation": None}]}
    version = next((v for v in scheme.get("versions") or [] if level in v["course_levels"]), None)
    if version is None:
        return {**out, "result": "unknown", "conditions": [
            {"code": "course_level", "result": "unknown", "reason": "not_covered", "citation": None}]}

    results: list[dict] = []
    for cond in version.get("conditions") or []:
        applies = _applies(cond, a)
        if applies is False:
            continue
        res = check_condition(cond, a) if applies else _result(cond, "unknown", "answer_missing")
        if any(r["code"] == res["code"] and r["result"] == res["result"] for r in results):
            continue  # e.g. two "community" rules both unknown because community is missing
        results.append(res)
    return {**out, "version": version["id"], "result": overall(results), "conditions": results}
