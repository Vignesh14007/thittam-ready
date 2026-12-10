"""Milestone 4 Stage B: "I don't know my scheme" (app/schemes/finder.py, POST /api/suitable, the picker)."""
import itertools
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import main
from app.eligibility.engine import normalise
from app.schemes import finder
from app.schemes.catalog import all_schemes, get_scheme, to_engine
from app.schemes.finder import MAX_QUESTIONS, QUESTIONS, find_schemes, questions
from app.web.routes import SuitableAnswers
from app.web.texts import TEXTS

CHECKABLE = {s.id for s in all_schemes() if s.mode == "browse_and_check" and s.status == "active"}
BROWSE_ONLY = {s.id for s in all_schemes() if s.mode == "browse_only"}
ALL_DOCS = {"aadhaar", "community", "income", "marksheet"}


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def docs(gender="female", community="BC", income="2,00,000", name="KAVYA S"):
    return [{"doc_type": "aadhaar", "fields": {"name": name, "dob": "2005-03-01", "gender": gender}},
            {"doc_type": "community", "fields": {"name": name, "community": community}},
            {"doc_type": "income", "fields": {"name": name, "annual_income": income}}]


def post(client, documents, answers=None, **extra):
    body = {"consent": True, "adult": True, "documents": documents, "answers": answers or {}, **extra}
    return client.post("/api/suitable", json=body)


def ids(result, group):
    return [x["id"] for x in result[group]]


def everything(result):
    return {x["id"] for g in ("likely", "possible", "not_eligible") for x in result[g]}


# ---------- the profile comes from the confirmed documents ----------

def test_profile_comes_from_confirmed_fields(client):
    r = post(client, docs(gender="female", community="BC"), {"course_level": "ug"}).json()
    no = {x["id"]: [c["code"] for c in x["reasons"]] for x in r["not_eligible"]}
    assert no["sc_st_postmatric"] == ["community"] and no["tamizh_pudhalvan"] == ["gender"]
    assert "pudhumai_penn" not in no
    # Same answers, but the confirmed Aadhaar now says male and the community certificate SC.
    r = post(client, docs(gender="male", community="SC"), {"course_level": "ug"}).json()
    no = {x["id"]: [c["code"] for c in x["reasons"]] for x in r["not_eligible"]}
    assert no["pudhumai_penn"] == ["gender"] and no["bc_mbc_dnc_postmatric"] == ["community"]
    assert "sc_st_postmatric" in ids(r, "likely")


def test_income_from_income_certificate(client):
    rich = post(client, docs(community="SC", income="9,00,000"), {"course_level": "ug"}).json()
    assert [c["code"] for c in next(x for x in rich["not_eligible"] if x["id"] == "sc_st_postmatric")["reasons"]] \
        == ["income"]


def test_profile_fields_cannot_be_typed_in_the_answers(client):
    for field in ("gender", "community", "annual_income", "name"):
        assert post(client, docs(), {field: "x"}).status_code == 422


def test_missing_document_means_unknown_not_guessed(client):
    only_aadhaar = docs()[:1]
    r = post(client, only_aadhaar, {"course_level": "ug"}).json()
    sc = next(x for g in ("possible", "not_eligible") for x in r[g] if x["id"] == "sc_st_postmatric")
    assert sc in r["possible"] and set(sc["missing_docs"]) == {"community", "income", "marksheet"}


# ---------- questions ----------

def test_course_level_first_and_alone_at_the_start():
    assert questions({"gender": "female", "community": "BC", "annual_income": 200000}) == ["course_level"]


PROFILES = [dict(zip(("gender", "community", "annual_income", "course_level"), combo))
            for combo in itertools.product(("female", "male", "transgender"), ("BC", "MBC", "SC", "ST", "OC"),
                                           (100000, 900000), ("class_11_12", "diploma", "ug", "pg", None))]


@pytest.mark.parametrize("profile", PROFILES, ids=lambda p: "-".join(str(v) for v in p.values()))
def test_only_questions_that_change_a_result(profile):
    engines = [to_engine(get_scheme(i)) for i in sorted(CHECKABLE)]
    asked = questions(profile, engines)
    assert asked[0] == "course_level" and len(asked) <= MAX_QUESTIONS and len(set(asked)) == len(asked)
    a = normalise(profile)
    useful = {f for f in QUESTIONS[1:] if finder._relevant(f, a) and any(finder._useful_for(e, a, f) for e in engines)}
    assert set(asked[1:]) <= useful            # every question asked changes something ...
    if len(asked) < MAX_QUESTIONS:
        assert set(asked[1:]) == useful        # ... and none that would is left out (unless 5 are already shown)


def test_questions_are_ranked_by_schemes_affected():
    profile = {"gender": "female", "community": "BC", "annual_income": 200000, "course_level": "ug"}
    engines = [to_engine(get_scheme(i)) for i in sorted(CHECKABLE)]
    asked = questions(profile, engines)
    a = normalise(profile)
    counts = [sum(finder._useful_for(e, a, f) for e in engines) for f in asked[1:]]
    assert counts == sorted(counts, reverse=True)


def test_a_question_that_cannot_matter_is_not_asked():
    # Government school -> the Tamizh Pudhalvan medium rule is needs_confirmation, so asking the medium is useless.
    p = {"gender": "male", "community": "OC", "annual_income": 100000, "course_level": "ug",
         "govt_school_6_12": "government"}
    assert "medium_of_instruction" not in questions(p)
    # Aided school -> Tamil medium only (verified): now the answer decides it.
    assert "medium_of_instruction" in questions({**p, "govt_school_6_12": "aided"})


@pytest.mark.parametrize("community", ["MBC", "DNC", "SC", "ST", "OC", None])
def test_christian_adi_dravidar_only_with_bc(community):
    p = {"gender": "female", "community": community, "annual_income": 100000, "course_level": "ug"}
    assert "christian_adi_dravidar" not in questions(p)


def test_christian_adi_dravidar_asked_with_bc():
    p = {"gender": "female", "community": "BC", "annual_income": 100000, "course_level": "ug"}
    assert "christian_adi_dravidar" in questions(p)


def test_hidden_answers_are_ignored(client):
    """An answer to a question that isn't shown can't change anything (and isn't used)."""
    base = post(client, docs(community="SC"), {"course_level": "ug"}).json()
    assert "christian_adi_dravidar" not in base["questions"]
    with_extra = post(client, docs(community="SC"), {"course_level": "ug", "christian_adi_dravidar": "yes"}).json()
    assert with_extra == base


def test_every_question_has_texts_and_an_answer_field():
    assert set(QUESTIONS) == set(SuitableAnswers.model_fields)
    for lang in ("en", "ta"):
        html = TestClient(main.app).get(f"/?lang={lang}").text
        qtext = json.loads(html.split("const QTEXT = ")[1].split(";\n")[0])
        assert set(qtext) == set(QUESTIONS)
        for field, (label, options) in qtext.items():
            assert label in TEXTS[lang].values() and options  # an existing question text + its answers
            values = finder.QUESTION_VALUES[field]
            assert set(options) == {str(v) for v in values}


# ---------- the list ----------

def test_groups_likely_possible_not_eligible(client):
    r = post(client, docs(gender="male", community="SC"),
             {"course_level": "ug", "hostel_type": "paid_college_hostel", "college_type": "aided",
              "govt_school_6_12": "aided"}).json()
    assert r["ready"]
    for x in r["likely"]:
        assert x["to_confirm"] == 0 and x["met"] > 0
    for x in r["possible"]:
        assert x["to_confirm"] > 0 and not x["reasons"]
    for x in r["not_eligible"]:
        assert x["reasons"] and all(c["text"]["en"] and c["text"]["ta"] for c in x["reasons"])


def test_not_ready_before_course_level(client):
    r = post(client, docs()).json()
    assert not r["ready"] and r["questions"] == ["course_level"]


def _variant(base, new_id, docs_):
    from app.schemes.schema import DocumentNeed
    return base.model_copy(update={
        "id": new_id, "name_en": new_id,
        "documents_required": [DocumentNeed(doc=d, use="checkable") for d in docs_]})


def test_ranking_fewest_to_confirm_then_fewest_missing_docs_then_name(monkeypatch):
    sc = get_scheme("sc_st_postmatric")              # an SC student is likely eligible for this one (0 to confirm)
    pudhumai = get_scheme("pudhumai_penn")           # a boy can't get this one
    tamizh = get_scheme("tamizh_pudhalvan")          # possibly: 2 to confirm with these answers
    hess = get_scheme("higher_education_special_scholarship")  # possibly: 3 to confirm
    schemes = [
        _variant(sc, "c_more_missing", ["aadhaar", "marksheet"]),
        _variant(sc, "b_none_missing", ["aadhaar"]),
        _variant(sc, "a_none_missing", ["aadhaar"]),
        hess, tamizh, pudhumai,
    ]
    monkeypatch.setattr(finder, "checkable_schemes", lambda: schemes)
    r = find_schemes({"gender": "male", "community": "SC", "annual_income": 100000, "course_level": "ug"},
                     {"aadhaar", "community", "income"})
    assert ids(r, "likely") == ["a_none_missing", "b_none_missing", "c_more_missing"]
    keys = [(x["to_confirm"], len(x["missing_docs"]), x["name"]["en"]) for x in r["possible"]]
    assert keys == sorted(keys) and len(keys) == 2  # equal "to confirm" + missing docs here -> by name
    assert ids(r, "not_eligible") == ["pudhumai_penn"]


def test_benefit_kinds_do_not_change_the_order(monkeypatch):
    sc = get_scheme("sc_st_postmatric")
    many = sc.model_copy(update={"id": "z_many", "name_en": "z_many", "categories": sc.categories.model_copy(
        update={"benefit_type": ["scholarship", "hostel", "exam_fee"]})})
    few = sc.model_copy(update={"id": "a_few", "name_en": "a_few"})
    monkeypatch.setattr(finder, "checkable_schemes", lambda: [many, few])
    r = find_schemes({"gender": "male", "community": "SC", "annual_income": 100000, "course_level": "ug"}, ALL_DOCS)
    assert ids(r, "likely") == ["a_few", "z_many"]


# ---------- Diploma and ITI are separate course levels ----------

def _level_result(scheme_id, level):
    from app.eligibility.engine import check_eligibility
    res = check_eligibility(to_engine(get_scheme(scheme_id)),
                            {"course_level": level, "gender": "male", "community": "SC", "annual_income": 100000})
    return next(c for c in res["conditions"] if c["code"] == "course_level")


def test_tamizh_pudhalvan_iti_is_eligible_on_level():
    assert _level_result("tamizh_pudhalvan", "iti")["result"] == "eligible"


def test_higher_education_special_iti_is_unknown_and_diploma_eligible():
    iti = _level_result("higher_education_special_scholarship", "iti")
    assert iti["result"] == "unknown" and iti["reason"] == "needs_confirmation"
    assert _level_result("higher_education_special_scholarship", "diploma")["result"] == "eligible"


COLLEGE_ONLY = ("pudhumai_penn", "tamizh_pudhalvan", "higher_education_special_scholarship")


@pytest.mark.parametrize("gender", ["female", "male"])
def test_class_11_is_not_eligible_for_college_only_schemes(gender):
    """A course level that is not in a scheme's rules stays "not eligible" (never "possibly")."""
    r = find_schemes({"gender": gender, "community": "SC", "annual_income": 100000, "course_level": "class_11_12"},
                     ALL_DOCS)
    for sid in COLLEGE_ONLY:
        assert sid in ids(r, "not_eligible"), sid
    for item in r["not_eligible"]:
        if item["id"] in COLLEGE_ONLY:
            assert any(x["code"] == "course_level" for x in item["reasons"]), item["id"]


@pytest.mark.parametrize("scheme_id, community, expected", [
    ("pudhumai_penn", "BC", "eligible"),           # official EN + TA pages name ITI
    ("bc_mbc_dnc_postmatric", "BC", "eligible"),   # bcw.tn.gov.in: "studying ITI, Diploma in Polytechnics, ..."
    ("sc_st_postmatric", "SC", "eligible"),        # ADW guidelines: "ITI courses"
    ("sc_st_postmatric", "ST", "eligible"),        # Tribal Welfare page: "ITI courses"
    ("tamizh_pudhalvan", "BC", "eligible"),
    ("higher_education_special_scholarship", "SC", "unknown"),  # ITI not named: needs_confirmation
])
def test_iti_course_level_per_scheme(scheme_id, community, expected):
    from app.eligibility.engine import check_eligibility
    res = check_eligibility(to_engine(get_scheme(scheme_id)),
                            {"course_level": "iti", "gender": "female", "community": community,
                             "annual_income": 100000})
    levels = [c for c in res["conditions"] if c["code"] == "course_level"]
    assert levels and all(c["result"] == expected for c in levels), levels
    assert all(c["reason"] != "not_covered" for c in levels)


def test_iti_rules_are_verified_with_quotes_naming_iti():
    for sid in ("pudhumai_penn", "bc_mbc_dnc_postmatric", "sc_st_postmatric"):
        college = next(v for v in get_scheme(sid).who if v.id == "college")
        assert "iti" in college.student_levels
        iti = [c for c in college.conditions if c.code == "course_level" and "iti" in (c.when or {}).get("student_level", [])]
        assert iti and all(c.status == "verified" and "ITI" in c.source_quote for c in iti), sid


def test_bc_iti_income_limit_applies():
    from app.eligibility.engine import check_eligibility
    res = check_eligibility(to_engine(get_scheme("bc_mbc_dnc_postmatric")),
                            {"course_level": "iti", "community": "BC", "annual_income": 300000,
                             "college_type": "government"})
    assert res["result"] == "not_eligible"
    assert any(c["code"] == "income" and c["result"] == "not_eligible" for c in res["conditions"])


@pytest.mark.parametrize("lang, diploma, iti", [("en", "Diploma", "ITI"), ("ta", "டிப்ளமா", "ஐடிஐ")])
def test_diploma_and_iti_are_two_options(client, lang, diploma, iti):
    levels = TEXTS[lang]["course_levels"]
    assert levels["diploma"] == diploma and levels["iti"] == iti
    html = client.get(f"/?lang={lang}").text
    course = html.split('id="course-level"')[1].split("</select>")[0]
    assert '<option value="iti">' in course and '<option value="diploma">' in course
    assert set(finder.QUESTION_VALUES["course_level"]) == set(levels)


def test_report_accepts_iti(client):
    body = {"consent": True, "adult": True, "scheme": "tamizh_pudhalvan", "explain": False,
            "documents": docs(gender="male"), "answers": {"course_level": "iti"}}
    r = client.post("/api/report", json=body)
    assert r.status_code == 200
    assert any(i["title"]["en"] == "Course level: Meets the official rule." for i in r.json()["ok"])


@pytest.mark.parametrize("lang, heading", [("en", "Documents to add"), ("ta", "சேர்க்க வேண்டிய ஆவணங்கள்")])
def test_dont_know_mode_heading(client, lang, heading):
    html = client.get(f"/?lang={lang}").text
    assert TEXTS[lang]["finder"]["docs_to_add"] == heading
    assert html.count('class="checklist-heading') == 2 and "T.finder.docs_to_add" in html


def test_browse_only_schemes_are_never_listed(client):
    for community in ("SC", "BC", "MBC"):
        for level in ("class_11_12", "diploma", "ug", "pg"):
            r = post(client, docs(community=community), {"course_level": level}).json()
            assert everything(r) == CHECKABLE and not everything(r) & BROWSE_ONLY


# ---------- privacy ----------

def test_no_personal_values_in_the_answer_or_logs(client, caplog):
    caplog.set_level(logging.INFO)
    secret = "SECRETNAME XYZ"
    r = post(client, docs(name=secret, income="1,23,456"), {"course_level": "ug", "college_type": "aided"})
    assert r.status_code == 200
    for value in (secret, "SECRETNAME", "123456", "1,23,456", "2005-03-01"):
        assert value not in r.text and value not in caplog.text
    assert "female" not in caplog.text and "aided" not in caplog.text
    assert "suitable: questions=" in caplog.text


def test_answer_has_only_codes_counts_and_static_texts(client):
    r = post(client, docs(), {"course_level": "ug"}).json()
    assert set(r) == {"questions", "ready", "likely", "possible", "not_eligible"}
    for g in ("likely", "possible", "not_eligible"):
        for x in r[g]:
            assert set(x) == {"id", "name", "met", "to_confirm", "missing_docs", "reasons", "under_review", "closed"}


def test_consent_and_validation(client):
    assert post(client, docs(), consent=False).status_code == 400
    assert client.post("/api/suitable", content=b"not json", headers={"content-type": "application/json"}).status_code == 422
    assert post(client, []).status_code == 422
    assert post(client, docs(), {"course_level": "phd"}).status_code == 422
    assert post(client, docs(), scheme="pudhumai_penn").status_code == 422  # unknown key refused


# ---------- the page ----------

@pytest.mark.parametrize("lang", ["en", "ta"])
def test_picker_only_check_schemes_and_dont_know_first(client, lang):
    import html as h
    html = h.unescape(client.get(f"/?lang={lang}").text)
    picker = html.split('<select id="scheme"')[1].split("</select>")[0]
    values = [part.split('"')[0] for part in picker.split('<option value="')[1:]]
    assert values[0] == "any" and TEXTS[lang]["finder"]["dont_know"] in picker
    assert set(values[1:]) == CHECKABLE
    assert " selected" not in picker  # the first option ("I don't know my scheme") is the default


def test_page_has_finder_parts(client):
    html = client.get("/").text
    assert 'id="finder-box"' in html and 'fetch("/api/suitable"' in html
    assert '"any": DOC_ORDER' in html                    # general document list
    assert 'more.id = "not-eligible"' in html and 'createElement("details")' in html  # hidden by default
