"""Phase 4: eligibility rule engine + the official rule files."""
import json
import re
from pathlib import Path

import pytest

from app.eligibility.engine import (NUMBER_CHECKS, check_condition, check_eligibility, default_schemes,
                                    is_official_url, load_scheme, mentions_number, normalise)
from app.eligibility.messages import CONFIRM, RESULTS, TITLES, condition_text, static_explanation
from app.rag.store import load_sources

ROOT = Path(__file__).resolve().parent.parent
URL = "https://bcw.tn.gov.in/sub_page/8"


def cond(**kw) -> dict:
    base = {"code": "income", "field": "annual_income", "check": "max", "value": 250000, "source_url": URL,
            "source_quote": "income should not exceed Rs.2.5 lakh", "source_type": "typed", "verified_on": "2026-12-05",
            "status": "verified"}
    return {**base, **kw}


def scheme(*conditions, levels=("ug",)) -> dict:
    return {"id": "test", "versions": [{"id": "college", "course_levels": list(levels), "conditions": list(conditions)}]}


# ---------- single conditions ----------

def test_max_eligible_and_not_eligible():
    assert check_condition(cond(), {"annual_income": 250000})["result"] == "eligible"  # "not exceed" = equal is OK
    assert check_condition(cond(), {"annual_income": 250001})["result"] == "not_eligible"


def test_one_of():
    c = cond(code="gender", field="gender", check="one_of", value=["female"])
    assert check_condition(c, {"gender": "female"})["result"] == "eligible"
    assert check_condition(c, {"gender": "male"})["result"] == "not_eligible"


def test_needs_confirmation_is_always_unknown_never_a_guess():
    c = cond(status="needs_confirmation", conflict="two pages disagree")
    for income in (0, 100000, 9_999_999, None):
        r = check_condition(c, {"annual_income": income})
        assert (r["result"], r["reason"]) == ("unknown", "needs_confirmation")
        assert r["citation"]["conflict"] == "two pages disagree"


def test_missing_answer_is_unknown():
    r = check_condition(cond(), {})
    assert (r["result"], r["reason"]) == ("unknown", "answer_missing")


def test_fixed_checks():
    assert check_condition(cond(check="not_offered", value=None), {})["result"] == "not_eligible"
    assert check_condition(cond(check="no_limit", value=None), {})["result"] == "eligible"
    r = check_condition(cond(check="not_asked", field=None), {})
    assert (r["result"], r["reason"]) == ("unknown", "not_asked")


def test_every_result_has_a_citation():
    r = check_condition(cond(), {"annual_income": 1})
    assert r["citation"] == {"source_url": URL, "source_quote": "income should not exceed Rs.2.5 lakh",
                             "source_type": "typed", "verified_on": "2026-12-05", "status": "verified"}


# ---------- whole scheme ----------

def test_overall_eligible():
    r = check_eligibility(scheme(cond()), {"course_level": "ug", "annual_income": 100000})
    assert (r["version"], r["result"]) == ("college", "eligible")


def test_overall_not_eligible_beats_unknown():
    s = scheme(cond(), cond(code="x", status="needs_confirmation"))
    assert check_eligibility(s, {"course_level": "ug", "annual_income": 300000})["result"] == "not_eligible"
    assert check_eligibility(s, {"course_level": "ug", "annual_income": 100000})["result"] == "unknown"


def test_when_and_unless():
    s = scheme(cond(when={"community": ["BC"]}),
               cond(check="no_limit", value=None, when={"community": ["MBC"]}),
               cond(code="community", field="community", check="one_of", value=["BC", "MBC"],
                    unless={"community": ["SC"]}))
    bc = check_eligibility(s, {"course_level": "ug", "community": "BC", "annual_income": 300000})
    assert [(c["code"], c["result"]) for c in bc["conditions"]] == [("income", "not_eligible"), ("community", "eligible")]
    mbc = check_eligibility(s, {"course_level": "ug", "community": "MBC", "annual_income": 900000})
    assert mbc["result"] == "eligible"
    sc = check_eligibility(s, {"course_level": "ug", "community": "SC", "annual_income": 1})
    assert sc["conditions"] == [] and sc["result"] == "unknown"  # no rule applied: never "eligible" by default


def test_missing_answer_used_by_when_is_unknown_once():
    s = scheme(cond(when={"community": ["BC"]}), cond(when={"community": ["SC"]}))
    r = check_eligibility(s, {"course_level": "ug"})
    assert [(c["code"], c["result"], c["reason"]) for c in r["conditions"]] == [("income", "unknown", "answer_missing")]


def test_course_level_missing_or_not_covered():
    r = check_eligibility(scheme(cond()), {"annual_income": 1})
    assert (r["result"], r["conditions"][0]["reason"]) == ("unknown", "answer_missing")
    r = check_eligibility(scheme(cond()), {"course_level": "pg", "annual_income": 1})
    assert (r["result"], r["conditions"][0]["reason"]) == ("unknown", "not_covered")


def test_normalise():
    a = normalise({"community": " bc ", "gender": "Female", "annual_income": "2,40,000", "course_level": "",
                   "first_graduate": True})
    assert a == {"community": "BC", "gender": "female", "annual_income": 240000, "course_level": None,
                 "govt_school_6_12": None, "college_type": None, "first_graduate": "yes", "ug_course": None,
                 "seat_quota": None}


def test_output_never_contains_the_answers():
    s = default_schemes()["sc_st_postmatric"]
    r = check_eligibility(s, {"course_level": "ug", "community": "ST", "annual_income": 187654})
    assert "187654" not in json.dumps(r)


# ---------- the real rule files (rules/*.yaml) ----------

def schemes():
    return default_schemes()


def run(scheme_id, **answers):
    r = check_eligibility(schemes()[scheme_id], answers)
    return r["result"], {c["code"]: (c["result"], c["reason"]) for c in r["conditions"]}


def run_full(scheme_id, code="income", **answers):
    """The full engine result for one condition code."""
    r = check_eligibility(schemes()[scheme_id], answers)
    return next(c for c in r["conditions"] if c["code"] == code)


def test_all_rule_files_load_with_school_and_college_versions():
    assert set(schemes()) == {"bc_mbc_dnc_postmatric", "sc_st_postmatric", "pudhumai_penn"}
    for s in schemes().values():
        assert [v["id"] for v in s["versions"]] == ["school", "college"]
        levels = [lvl for v in s["versions"] for lvl in v["course_levels"]]
        assert sorted(levels) == sorted(["class_11_12", "diploma", "ug", "pg"])  # each level in exactly one version


def _norm(text: str) -> str:
    return " ".join(text.replace(chr(0x200C), "").replace(chr(0x200D), "").split())


def test_every_quote_is_really_in_the_saved_official_text():
    """source_quote must be copied word for word from data/go_pdfs/ (the text of source_url)."""
    texts: dict[str, str] = {}
    for src in load_sources():
        texts[src.source_url] = texts.get(src.source_url, "") + _norm(src.body)
    ocr_urls = {s.source_url for s in load_sources() if "OCR" in s.method}
    sources_md = (ROOT / "rules" / "sources.md").read_text(encoding="utf-8")
    for s in schemes().values():
        for v in s["versions"]:
            for c in v["conditions"]:
                assert c["source_url"] in texts, f"{s['id']}: {c['source_url']} not saved in data/go_pdfs"
                for src in (c, c.get("also_in") or c):  # the main source and the optional typed confirmation
                    assert _norm(src["source_quote"]) in texts[src["source_url"]], f"{s['id']}/{c['code']}: quote not found"
                    # source_type must match how we really read the saved text
                    assert (src["source_type"] == "scanned_ocr") == (src["source_url"] in ocr_urls), src["source_url"]
                assert c["source_url"] in sources_md
                assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(c["verified_on"]))


def test_saved_sources_are_official_and_dated():
    for src in load_sources():
        assert is_official_url(src.source_url)
        assert set(src.schemes) <= set(schemes())


def test_rule_file_validation_refuses_unofficial_or_unsure_values(tmp_path):
    bad = {"id": "x", "versions": [{"id": "college", "course_levels": ["ug"], "conditions": [cond()]}]}
    for change, msg in [({"source_url": "https://example.com/scholarship"}, "official"),
                        ({"source_url": "https://tnadwscholarship.in/"}, "official"),
                        ({"source_type": "website"}, "source_type"),
                        ({"depends_en": "only English"}, "depends_ta"),
                        ({"status": "maybe"}, "status"),
                        ({"value": None}, "number"),
                        ({"source_quote": " "}, "source_quote")]:
        bad["versions"][0]["conditions"] = [cond(**change)]
        p = tmp_path / "x.yaml"
        p.write_text(json.dumps(bad))  # JSON is valid YAML
        with pytest.raises(ValueError, match=msg):
            load_scheme(p)


def test_bc_school_income_limit_only_for_bc():
    assert run("bc_mbc_dnc_postmatric", course_level="class_11_12", community="BC", annual_income=300000)[0] == "not_eligible"
    _, items = run("bc_mbc_dnc_postmatric", course_level="class_11_12", community="MBC", annual_income=900000)
    assert items["income"] == ("eligible", None)
    assert items["institution_and_medium"] == ("unknown", "not_asked")


def test_bc_college_income_uses_college_type():
    def income(**kw):
        return run("bc_mbc_dnc_postmatric", community="BC", **kw)[1]["income"]
    # Govt / aided diploma and PG: Rs.2.5 lakh in the text and every column of the table
    assert income(course_level="diploma", college_type="aided", annual_income=250000) == ("eligible", None)
    assert income(course_level="pg", college_type="government", annual_income=250001) == ("not_eligible", None)
    # Govt / aided UG: up to 2.5 lakh is fine; above, only 3-year degrees have "No ceiling" -> unknown
    assert income(course_level="ug", college_type="government", annual_income=200000) == ("eligible", None)
    assert income(course_level="ug", college_type="aided", annual_income=400000) == ("unknown", "needs_more_detail")
    # Self-financing: only Government-quota seats are mentioned -> unknown
    assert income(course_level="ug", college_type="self_financing", annual_income=1) == ("unknown", "needs_confirmation")
    # No college type yet -> asked for, never guessed
    assert income(course_level="ug", annual_income=1) == ("unknown", "answer_missing")
    assert run("bc_mbc_dnc_postmatric", course_level="ug", community="OC", annual_income=1)[0] == "not_eligible"


def test_bc_ug_course_length_govt_and_aided():
    """Official table: 3-year UG degree (Govt & Aided) "No ceiling"; 4-year professional "Not exceeding Rs.2.50 Lakh"."""
    def income(**kw):
        return run("bc_mbc_dnc_postmatric", community="BC", course_level="ug", **kw)[1]["income"]
    for ct in ("government", "aided"):
        assert income(college_type=ct, ug_course="degree_3yr", annual_income=900000) == ("eligible", None)
        assert income(college_type=ct, ug_course="professional_4yr", annual_income=250000) == ("eligible", None)
        assert income(college_type=ct, ug_course="professional_4yr", annual_income=250001) == ("not_eligible", None)
        # not answered: same as before (<= 2.5 lakh eligible, above -> unknown)
        assert income(college_type=ct, annual_income=200000) == ("eligible", None)
        assert income(college_type=ct, annual_income=400000) == ("unknown", "needs_more_detail")


def test_bc_seat_quota_self_financing():
    def income(**kw):
        return run("bc_mbc_dnc_postmatric", community="BC", college_type="self_financing", **kw)[1]["income"]
    # Government quota: only where the table names "Self Finance (Govt quota)" -> Rs.2.5 lakh, verified
    gq = dict(seat_quota="government")
    assert income(**gq, course_level="ug", ug_course="professional_4yr", annual_income=250000) == ("eligible", None)
    assert income(**gq, course_level="ug", ug_course="professional_4yr", annual_income=250001) == ("not_eligible", None)
    assert income(**gq, course_level="pg", annual_income=100000) == ("eligible", None)
    assert income(**gq, course_level="pg", annual_income=300000) == ("not_eligible", None)
    # 3-year degree / diploma / course length not answered: the table doesn't say -> unknown
    for kw in ({"course_level": "ug", "ug_course": "degree_3yr"}, {"course_level": "ug"}, {"course_level": "diploma"}):
        assert income(**gq, **kw, annual_income=100000) == ("unknown", "needs_confirmation")
    # Management quota: not mentioned in the table -> unknown, never "not eligible"
    for lvl in ("diploma", "ug", "pg"):
        assert income(seat_quota="management", course_level=lvl, annual_income=100000) == ("unknown", "needs_confirmation")
    # Quota not answered -> unknown, with a hint to answer it
    r = run_full("bc_mbc_dnc_postmatric", community="BC", college_type="self_financing", course_level="pg",
                 annual_income=100000)
    assert "seat type" in condition_text(r, "en")["help"] and "இட வகை" in condition_text(r, "ta")["help"]


def test_follow_up_answers_are_ignored_when_they_dont_apply():
    """A diploma student can't be a "4-year UG" student; a Government college has no seat quota question."""
    a = normalise({"course_level": "diploma", "college_type": "government", "ug_course": "professional_4yr",
                   "seat_quota": "management"})
    assert a["ug_course"] is None and a["seat_quota"] is None
    a = normalise({"course_level": "ug", "college_type": "self_financing", "ug_course": "degree_3yr",
                   "seat_quota": "government"})
    assert (a["ug_course"], a["seat_quota"]) == ("degree_3yr", "government")
    base = dict(course_level="pg", community="BC", college_type="government", annual_income=900000)
    assert run("bc_mbc_dnc_postmatric", **base) == run("bc_mbc_dnc_postmatric", **base, ug_course="degree_3yr")


def test_every_bc_college_answer_gets_an_income_rule():
    """No combination of the follow-up questions may fall through with NO income rule (that would look eligible)."""
    s = schemes()["bc_mbc_dnc_postmatric"]
    for lvl in ("diploma", "ug", "pg"):
        for ct in ("government", "aided", "self_financing", None):
            for ugc in ("degree_3yr", "professional_4yr", None):
                for q in ("government", "management", None):
                    r = check_eligibility(s, {"course_level": lvl, "community": "BC", "annual_income": 100000,
                                              "college_type": ct, "ug_course": ugc, "seat_quota": q})
                    assert [c["code"] for c in r["conditions"]].count("income") == 1, (lvl, ct, ugc, q)


def test_null_in_when_means_not_answered():
    c = cond(when={"college_type": ["self_financing"], "seat_quota": [None]})
    assert check_eligibility(scheme(c), {"course_level": "ug", "college_type": "self_financing",
                                         "annual_income": 1})["result"] == "eligible"
    assert check_eligibility(scheme(c), {"course_level": "ug", "college_type": "self_financing",
                                         "seat_quota": "government", "annual_income": 1})["conditions"] == []


def test_first_graduate_answer_never_changes_the_result():
    """The official table gives Rs.2.5 lakh for first graduates AND non-first graduates: it only picks the benefit."""
    for level in ("diploma", "ug", "pg"):
        for income in (100000, 300000):
            base = dict(course_level=level, community="MBC", college_type="government", annual_income=income)
            assert run("bc_mbc_dnc_postmatric", **base, first_graduate="yes") == \
                run("bc_mbc_dnc_postmatric", **base, first_graduate="no")


def test_sc_and_st_rules():
    for community in ("SC", "ST"):
        assert run("sc_st_postmatric", course_level="ug", community=community, annual_income=250000)[0] == "eligible"
        assert run("sc_st_postmatric", course_level="class_11_12", community=community,
                   annual_income=250001)[0] == "not_eligible"
    r = check_eligibility(schemes()["sc_st_postmatric"], {"course_level": "ug", "community": "SC", "annual_income": 1})
    assert {c["citation"]["source_url"] for c in r["conditions"]} == {"https://tnadw.tn.gov.in/scholarships/postmatric"}
    assert run("sc_st_postmatric", course_level="ug", community="BC", annual_income=1)[0] == "not_eligible"


def test_pudhumai_penn_schooling_and_gender_not_income():
    ok = dict(course_level="ug", gender="female", govt_school_6_12="government")
    assert run("pudhumai_penn", **ok)[0] == "eligible"
    assert run("pudhumai_penn", **ok, annual_income=99_000_000)[0] == "eligible"  # no income rule
    assert run("pudhumai_penn", **{**ok, "govt_school_6_12": "rte_then_government"})[0] == "eligible"
    assert run("pudhumai_penn", **{**ok, "gender": "male"})[0] == "not_eligible"
    assert run("pudhumai_penn", **{**ok, "govt_school_6_12": "no"})[0] == "not_eligible"
    assert run("pudhumai_penn", **{**ok, "course_level": "class_11_12"})[0] == "not_eligible"  # college only


def test_pudhumai_penn_unclear_cases_are_unknown():
    ok = dict(course_level="ug", gender="female", govt_school_6_12="government")
    assert run("pudhumai_penn", **{**ok, "govt_school_6_12": "aided"})[1]["govt_school_6_12"] == ("unknown", "needs_confirmation")
    assert run("pudhumai_penn", **{**ok, "course_level": "pg"})[1]["course_level"] == ("unknown", "needs_confirmation")


# ---------- static texts ----------

def test_texts_exist_for_every_code_and_result_in_both_languages():
    codes = {c["code"] for s in schemes().values() for v in s["versions"] for c in v["conditions"]}
    for lang in ("en", "ta"):
        assert codes <= set(TITLES[lang])
        assert set(RESULTS[lang]) == set(RESULTS["en"])


def test_static_explanation_cites_the_source():
    r = check_eligibility(schemes()["pudhumai_penn"], {"course_level": "class_11_12"})
    text = static_explanation(r, "ta")
    assert "https://tnsocialwelfare.tn.gov.in/ta/node/6617" in text
    assert condition_text(r["conditions"][0], "en")["text"] == RESULTS["en"]["not_eligible"]


# ---------- official sites only ----------

@pytest.mark.parametrize("url,ok", [
    ("https://tnadw.tn.gov.in/scholarships/postmatric", True), ("https://bcw.tn.gov.in/sub_page/8", True),
    ("https://scholarships.gov.in/", True), ("https://gov.in/", True),
    ("https://tnadwscholarship.in/", False), ("https://fakegov.in/", False), ("https://gov.in.evil.com/", False),
    ("https://example.com/tn.gov.in", False), ("ftp://bcw.tn.gov.in/x", False), ("not a url", False),
])
def test_is_official_url(url, ok):
    assert is_official_url(url) is ok


# ---------- numbers read by OCR ----------

@pytest.mark.parametrize("text,n,ok", [
    ("should not exceed Rs.2.50 lakh.", 250000, True), ("does not exceed Rs. 2,50,000/-", 250000, True),
    ("ரூ.2.50 இலட்சத்திற்கு மிகாமல்", 250000, True), ("₹2.5 lakh", 250000, True),
    ("Rs.2 lakh", 250000, False), ("Rs.2,00,000", 250000, False), ("no number", 250000, False),
])
def test_mentions_number(text, n, ok):
    assert mentions_number(text, n) is ok


def _load(tmp_path, condition):
    p = tmp_path / "x.yaml"
    p.write_text(json.dumps({"id": "x", "versions": [{"id": "college", "course_levels": ["ug"],
                                                       "conditions": [condition]}]}))
    return load_scheme(p)


def test_ocr_only_number_cannot_be_verified(tmp_path):
    with pytest.raises(ValueError, match="OCR"):
        _load(tmp_path, cond(source_type="scanned_ocr"))
    with pytest.raises(ValueError, match="OCR"):  # a confirmation that is itself OCR doesn't count
        _load(tmp_path, cond(source_type="scanned_ocr", also_in={
            "source_url": URL, "source_quote": "Rs.2.50 lakh", "source_type": "scanned_ocr"}))
    with pytest.raises(ValueError, match="OCR"):  # a typed text with a DIFFERENT number doesn't count
        _load(tmp_path, cond(source_type="scanned_ocr", also_in={
            "source_url": URL, "source_quote": "Rs.2 lakh", "source_type": "typed"}))


def test_ocr_number_ok_when_unconfirmed_or_backed_by_typed_text(tmp_path):
    _load(tmp_path, cond(source_type="scanned_ocr", status="needs_confirmation"))
    _load(tmp_path, cond(source_type="scanned_ocr", also_in={
        "source_url": URL, "source_quote": "Not exceeding Rs.2.50 Lakh", "source_type": "typed"}))
    _load(tmp_path, cond(code="community", field="community", check="one_of", value=["BC"],
                         source_type="scanned_ocr"))  # not a number: allowed


def test_real_rule_files_follow_the_ocr_rule():
    for s in schemes().values():
        for v in s["versions"]:
            for c in v["conditions"]:
                if c["check"] in NUMBER_CHECKS and c["status"] == "verified" and c["source_type"] == "scanned_ocr":
                    assert c.get("also_in", {}).get("source_type") == "typed"
                    assert mentions_number(c["also_in"]["source_quote"], c["value"])


def test_max_else_unknown():
    c = cond(check="max_else_unknown", depends_en="Depends on the course.", depends_ta="படிப்பைப் பொறுத்தது.")
    assert check_condition(c, {"annual_income": 250000})["result"] == "eligible"
    r = check_condition(c, {"annual_income": 250001})
    assert (r["result"], r["reason"]) == ("unknown", "needs_more_detail")
    assert r["depends"] == {"en": "Depends on the course.", "ta": "படிப்பைப் பொறுத்தது."}


# ---------- help line for every unknown ----------

ALL_ANSWERS = [
    {"course_level": lvl, "community": com, "annual_income": inc, "college_type": ct, "gender": "female",
     "govt_school_6_12": sch, "ug_course": ugc, "seat_quota": q}
    for lvl in ("class_11_12", "diploma", "ug", "pg", None) for com in ("BC", "MBC", "SC", "ST", None)
    for inc in (100000, 400000, None) for ct in ("government", "self_financing", None) for sch in ("aided", None)
    for ugc in ("degree_3yr", "professional_4yr", None) for q in ("government", "management", None)
]


def test_every_unknown_has_a_help_line_in_both_languages():
    seen = 0
    for s in schemes().values():
        for answers in ALL_ANSWERS:
            for c in check_eligibility(s, answers)["conditions"]:
                for lang in ("en", "ta"):
                    help_text = condition_text(c, lang)["help"]
                    if c["result"] == "unknown":
                        seen += 1
                        assert help_text.endswith(CONFIRM[lang]) and len(help_text) > len(CONFIRM[lang]) + 10
                    else:
                        assert help_text is None
    assert seen > 50


def test_rule_specific_depends_text_is_used():
    r = check_eligibility(schemes()["pudhumai_penn"], {"course_level": "ug", "gender": "female",
                                                         "govt_school_6_12": "aided"})
    help_ta = condition_text(next(c for c in r["conditions"] if c["result"] == "unknown"), "ta")["help"]
    assert "அரசு உதவி பெறும் பள்ளிகள் இல்லை" in help_ta
    assert "👉" in static_explanation(r, "en")
