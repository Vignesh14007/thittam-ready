"""Phase 3: cross-document checks, validity rules, report and POST /api/check. Fake data only."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import main
from app.matching.compare import check_dob, check_gender, check_names, make_docs, parse_dob
from app.matching.messages import FIXES, TITLES
from app.matching.report import readiness_score, run_checks
from app.matching.validity import (
    SchemeRules, add_months, check_expiry, check_missing, default_rules, load_rules, months_valid,
)

AADHAAR = {"doc_type": "aadhaar", "fields": {"name": "S. Vignesh", "dob": "2005-03-14", "gender": "male"}}
MARKS = {"doc_type": "marksheet", "fields": {"name": "VIGNESH S", "dob": "2005-03-14"}}
INCOME = {"doc_type": "income", "fields": {"name": "Vignesh S", "annual_income": "120000",
                                           "issue_date": "2026-06-01"}}
COMMUNITY = {"doc_type": "community", "fields": {"name": "S Vignesh", "parent_name": "Selvam",
                                                 "community": "MBC", "issue_date": "2020-01-10"}}
ALL_DOCS = [AADHAAR, COMMUNITY, INCOME, MARKS]
RULES = SchemeRules(id="test", name_en="Test", name_ta="Test", required_documents=("aadhaar", "community", "income",
                    "marksheet"), validity_months={"income": 12, "community": None})


def _doc(base: dict, **fields) -> dict:
    return {"doc_type": base["doc_type"], "fields": {**base["fields"], **fields}}


def _codes(items):
    return {(i["code"], i["status"]) for i in items}


# ---------- names across documents ----------

def test_names_match_on_all_documents():
    items = check_names(make_docs(ALL_DOCS))
    assert len(items) == 3  # every other document vs the Aadhaar
    assert all(i["code"] == "name_match" and i["status"] == "pass" for i in items)
    assert all(i["docs"][0] == "aadhaar" for i in items)


def test_name_mismatch_between_aadhaar_and_marksheet():
    items = check_names(make_docs([AADHAAR, _doc(MARKS, name="Ramesh S")]))
    assert items[0]["code"] == "name_mismatch" and items[0]["status"] == "fail"
    assert items[0]["docs"] == ["aadhaar", "marksheet"] and items[0]["fix_key"] == "fix_name"
    assert items[0]["reason"] == "different_names" and items[0]["score"] < 75


def test_name_check_is_a_warning():
    items = check_names(make_docs([AADHAAR, _doc(MARKS, name="Vigneshwaran S")]))
    assert _codes(items) == {("name_check", "warn")}


def test_empty_name_is_reported():
    items = check_names(make_docs([AADHAAR, _doc(MARKS, name="  ")]))
    assert _codes(items) == {("name_empty", "warn")}


def test_without_aadhaar_first_document_is_reference():
    items = check_names(make_docs([INCOME, _doc(MARKS, name="Ramesh")]))
    assert items[0]["docs"] == ["income", "marksheet"] and items[0]["status"] == "fail"


def test_second_document_of_same_type_gets_its_own_label():
    docs = make_docs([AADHAAR, MARKS, MARKS])
    assert [d.label for d in docs] == ["aadhaar", "marksheet", "marksheet_2"]


# ---------- date of birth ----------

def test_dob_match_and_mismatch():
    assert _codes(check_dob(make_docs([AADHAAR, MARKS]))) == {("dob_match", "pass")}
    items = check_dob(make_docs([AADHAAR, _doc(MARKS, dob="2005-04-14")]))
    assert _codes(items) == {("dob_mismatch", "fail")} and items[0]["fix_key"] == "fix_dob"


def test_year_only_aadhaar_same_year_is_a_warning():
    items = check_dob(make_docs([_doc(AADHAAR, dob="2005"), MARKS]))
    assert _codes(items) == {("dob_year_only", "warn")}
    assert items[0]["fix_key"] == "update_aadhaar_dob"


def test_year_only_aadhaar_other_year_fails():
    assert _codes(check_dob(make_docs([_doc(AADHAAR, dob="2004"), MARKS]))) == {("dob_mismatch", "fail")}


def test_dob_empty_or_missing_document():
    assert _codes(check_dob(make_docs([_doc(AADHAAR, dob=""), MARKS]))) == {("dob_empty", "warn")}
    assert check_dob(make_docs([AADHAAR, INCOME])) == []  # no marksheet: nothing to compare


@pytest.mark.parametrize("value, expected", [
    ("2005-03-14", (2005, date(2005, 3, 14))), ("2005", (2005, None)), ("2005-02-30", None),
    ("14/03/2005", None), ("", None), (None, None), ("1850", None),
])
def test_parse_dob(value, expected):
    assert parse_dob(value) == expected


# ---------- gender ----------

def test_gender_match_and_mismatch():
    other = {"doc_type": "community", "fields": {"name": "S Vignesh", "gender": "Male"}}
    assert _codes(check_gender(make_docs([AADHAAR, other]))) == {("gender_match", "pass")}
    other["fields"]["gender"] = "female"
    items = check_gender(make_docs([AADHAAR, other]))
    assert _codes(items) == {("gender_mismatch", "fail")} and items[0]["fix_key"] == "fix_gender"


def test_gender_on_one_document_only_is_not_compared():
    assert check_gender(make_docs([AADHAAR, MARKS])) == []


# ---------- missing documents + expiry ----------

def test_missing_document():
    items = check_missing(make_docs([AADHAAR, MARKS]), RULES)
    missing = [i for i in items if i["code"] == "doc_missing"]
    assert {i["doc_type"] for i in missing} == {"community", "income"}
    assert {i["fix_key"] for i in missing} == {"get_community", "get_income"}
    assert all(i["status"] == "fail" and i["docs"] == [] for i in missing)


def test_expiry_check_valid_expired_and_skipped():
    docs = make_docs([COMMUNITY, INCOME])
    items, skipped = check_expiry(docs, RULES, today=date(2026, 12, 5))
    assert _codes(items) == {("cert_valid", "pass")}  # income issued 2026-06-01, valid 12 months
    # community has validity None (not confirmed from the G.O.) -> skipped, not guessed
    assert [(s["code"], s["docs"]) for s in skipped] == [("expiry_not_checked", ["community"])]

    items, _ = check_expiry(docs, RULES, today=date(2027, 6, 2))
    assert _codes(items) == {("cert_expired", "fail")}


def test_expiry_skipped_when_value_missing_or_bad():
    rules = SchemeRules(id="x", name_en="x", name_ta="x", required_documents=(),
                        validity_months={"income": "TODO"})
    items, skipped = check_expiry(make_docs([INCOME, COMMUNITY]), rules)
    assert items == [] and len(skipped) == 2
    assert months_valid(rules, "income") is None and months_valid(RULES, "income") == 12


def test_issue_date_empty_and_future():
    docs = make_docs([_doc(INCOME, issue_date="")])
    assert _codes(check_expiry(docs, RULES)[0]) == {("issue_date_empty", "warn")}
    docs = make_docs([_doc(INCOME, issue_date="2030-01-01")])
    assert _codes(check_expiry(docs, RULES, today=date(2026, 12, 5))[0]) == {("issue_date_future", "warn")}


def test_add_months():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 6, 1), 12) == date(2027, 6, 1)


def test_project_rules_load_and_are_placeholders(tmp_path):
    rules = default_rules()
    assert {"bc_mbc_dnc_postmatric", "sc_st_postmatric", "pudhumai_penn"} <= set(rules)
    for r in rules.values():
        assert r.required_documents
        # Placeholders until confirmed from the official G.O.: the expiry check must be skipped.
        assert all(months_valid(r, t) is None for t in ("income", "community"))
    (tmp_path / "bad.yaml").write_text("id: bad\nrequired_documents: [passport]\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_rules(tmp_path)


# ---------- full report ----------

def test_report_all_good():
    rep = run_checks(ALL_DOCS, RULES, today=date(2026, 12, 5))
    assert rep["counts"]["fail"] == 0 and rep["counts"]["warn"] == 0
    assert rep["score"] == 100 and rep["score_is_temporary"] is True
    assert [s["code"] for s in rep["skipped"]] == ["expiry_not_checked"]


def test_report_problems_first_and_texts_in_tamil():
    rep = run_checks([AADHAAR, _doc(MARKS, name="Ramesh S")], RULES, lang="ta")
    assert rep["items"][0]["status"] == "fail"
    item = next(i for i in rep["items"] if i["code"] == "name_mismatch")
    assert item["title"].startswith("பெயர் பொருந்தவில்லை") and item["fix"] == FIXES["ta"]["fix_name"]
    assert 0 <= rep["score"] < 100


def test_readiness_score():
    assert readiness_score([]) is None
    assert readiness_score([{"status": "pass"}, {"status": "warn"}, {"status": "fail"}]) == 50


def test_every_code_and_fix_has_both_languages():
    assert TITLES["en"].keys() == TITLES["ta"].keys()
    assert FIXES["en"].keys() == FIXES["ta"].keys()
    assert {f"get_{t}" for t in ("aadhaar", "community", "income", "marksheet")} <= FIXES["en"].keys()


# Privacy: the results that may later go to Gemini must hold no names, dates or other values.
FAKE_NAMES = ["Vignesh", "Ramesh", "Selvam", "Priya", "விக்னேஷ்"]


def test_no_result_text_contains_a_name_or_value():
    docs = [_doc(AADHAAR, name="விக்னேஷ் S", dob="2005"), _doc(MARKS, name="Ramesh Selvam"),
            _doc(INCOME, name="Priya"), _doc(COMMUNITY, gender="female")]
    for lang in ("en", "ta"):
        rep = run_checks(docs, RULES, lang=lang, today=date(2026, 12, 5))
        text = json.dumps(rep, ensure_ascii=False).lower()
        for secret in FAKE_NAMES + ["2005-03-14", "120000", "mbc"]:
            assert secret.lower() not in text, secret
    # The checks did find the problems (Tamil vs English-letter names are "check" at worst, so count both).
    assert rep["counts"]["fail"] + rep["counts"]["warn"] >= 4


# ---------- POST /api/check ----------

@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


def _body(**kw):
    return {"consent": True, "adult": True, "lang": "en", "scheme": "bc_mbc_dnc_postmatric",
            "documents": [AADHAAR, MARKS], **kw}


def test_api_check(client):
    r = client.post("/api/check", json=_body())
    assert r.status_code == 200
    data = r.json()
    assert {"name_match", "dob_match", "doc_missing"} <= {i["code"] for i in data["items"]}
    assert data["scheme"] == "bc_mbc_dnc_postmatric" and isinstance(data["score"], int)
    assert "Vignesh" not in r.text and "2005-03-14" not in r.text


def test_api_check_without_scheme_skips_missing_documents(client):
    data = client.post("/api/check", json=_body(scheme=None)).json()
    assert data["scheme"] is None and "doc_missing" not in {i["code"] for i in data["items"]}


@pytest.mark.parametrize("change, status, code", [
    ({"consent": False}, 400, "consent_required"),
    ({"adult": False}, 400, "consent_required"),
    ({"scheme": "no_such_scheme"}, 400, "unknown_scheme"),
    ({"documents": []}, 422, "bad_request"),
    ({"documents": [{"doc_type": "passport", "fields": {"name": "Vignesh"}}]}, 422, "bad_request"),
    ({"documents": [AADHAAR] * 6}, 422, "bad_request"),
])
def test_api_check_rejects(client, change, status, code):
    r = client.post("/api/check", json=_body(**change))
    assert r.status_code == status and r.json()["detail"]["code"] == code
    assert "Vignesh" not in r.text  # errors never echo the input back


def test_api_check_bad_json_and_too_big(client):
    r = client.post("/api/check", content=b"{not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422
    long_name = _doc(AADHAAR, name="A" * 20_000)
    assert client.post("/api/check", json=_body(documents=[long_name])).status_code in (413, 422)


def test_home_page_has_scheme_picker(client):
    html = client.get("/").text
    assert 'id="scheme"' in html and 'value="pudhumai_penn"' in html and "/api/check" in html
