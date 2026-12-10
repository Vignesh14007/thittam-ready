"""Scheme catalog v2: the schema, the loader, the helpers and the real scheme files in rules/."""
import copy
import re
from pathlib import Path

import pytest
import yaml

from app.eligibility.engine import is_official_url
from app.rag.store import load_sources
from app.schemes import catalog
from app.schemes.catalog import (CatalogError, all_schemes, get_scheme, how_to_apply_steps, load_catalog, load_file,
                                 schemes_by_category, to_engine)
from pydantic import ValidationError

from app.schemes.schema import STEP_LABELS, Scheme
from app.web.texts import TEXTS
from app.schemes.profile_fields import ASK_USER, PROFILE_FIELDS, READABLE_DOCS, ask_user_fields, fields_from

ROOT = Path(__file__).resolve().parent.parent
RULES = ROOT / "rules"
TAMIL = re.compile(f"[{chr(0x0B80)}-{chr(0x0BFF)}]")
IDS = {"bc_mbc_dnc_postmatric", "sc_st_postmatric", "pudhumai_penn", "tamizh_pudhalvan",
       "first_graduate_fee_concession", "higher_education_special_scholarship", "sc_prematric_9_10",
       "pm_yasasvi_prematric", "adw_girls_incentive"}


def raw(scheme_id: str = "pudhumai_penn") -> dict:
    return yaml.safe_load((RULES / f"{scheme_id}.yaml").read_text(encoding="utf-8"))


def write(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / f"{data['id']}.yaml"
    p.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return p


def citations(s) -> list:
    """Every quote in a scheme: conditions (+ also_in), benefits, documents, how to apply, deadline, notes."""
    out = []
    for v in s.who:
        for c in v.conditions:
            out.append(c)
            if c.also_in:
                out.append(c.also_in)
    out += s.benefits_sources + s.documents_sources + s.how_to_apply.sources
    if s.deadline:
        out.append(s.deadline)
    out += s.notes
    return out


# ---------- the real scheme files ----------

def test_every_scheme_file_loads_and_passes_the_schema():
    schemes = load_catalog()
    assert set(schemes) == IDS == {p.stem for p in RULES.glob("*.yaml")}
    assert [s.id for s in all_schemes()] == sorted(IDS)  # file-name order, like before
    assert get_scheme("pudhumai_penn").name_ta == "புதுமைப் பெண்"
    assert get_scheme("no_such_scheme") is None


def _norm(text: str) -> str:
    return " ".join(text.replace(chr(0x200C), "").replace(chr(0x200D), "").split())


def test_every_quote_is_word_for_word_in_the_saved_official_text():
    texts: dict[str, str] = {}
    for src in load_sources():
        texts[src.source_url] = texts.get(src.source_url, "") + _norm(src.body)
    ocr_urls = {s.source_url for s in load_sources() if "OCR" in s.method}
    for s in all_schemes():
        for c in citations(s):
            assert c.source_url in texts, f"{s.id}: {c.source_url} not saved in data/go_pdfs"
            assert _norm(c.source_quote) in texts[c.source_url], f"{s.id}: quote not found: {c.source_quote[:60]}"
            if hasattr(c, "source_type"):
                assert (c.source_type == "scanned_ocr") == (c.source_url in ocr_urls), c.source_url


def test_every_url_is_official_and_listed_in_sources_md():
    sources_md = (RULES / "sources.md").read_text(encoding="utf-8")
    for s in all_schemes():
        urls = list(s.sources) + [c.source_url for c in citations(s)]
        if s.how_to_apply.portal_url:
            urls.append(s.how_to_apply.portal_url)
        for url in urls:
            assert is_official_url(url), f"{s.id}: {url}"
        for url in s.sources:
            assert url in sources_md, f"{s.id}: {url} missing from rules/sources.md"


def _pairs(node, path=""):
    """Every *_en key in a YAML tree, with its *_ta partner (or None)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k.endswith("_en"):
                yield f"{path}.{k}", v, node.get(k[:-3] + "_ta")
            yield from _pairs(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _pairs(v, f"{path}[{i}]")


def test_every_user_facing_text_has_english_and_tamil():
    for sid in IDS:
        pairs = list(_pairs(raw(sid)))
        keys = {p.rsplit(".", 1)[-1] for p, _, _ in pairs}
        assert {"name_en", "department_en", "benefits_en", "steps_en", "label_en"} <= keys
        for path, en, ta in pairs:
            assert en and ta, f"{sid}{path}: English and Tamil both needed"
            en_texts, ta_texts = (en, ta) if isinstance(en, list) else ([en], [ta])
            assert len(en_texts) == len(ta_texts), f"{sid}{path}"
            assert all(TAMIL.search(t) for t in ta_texts), f"{sid}{path}: the _ta text has no Tamil letters"


def _tamil_fields(node, path=""):
    """Every *_ta key in a YAML tree: (path, the text(s), its *_ta_source value or None)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k.endswith("_ta"):
                yield f"{path}.{k}", (v if isinstance(v, list) else [v]), node.get(f"{k}_source")
            yield from _tamil_fields(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _tamil_fields(v, f"{path}[{i}]")


def test_every_tamil_text_says_if_it_is_official_or_translated():
    for sid in IDS:
        fields = list(_tamil_fields(raw(sid)))
        assert {p.rsplit(".", 1)[-1] for p, _, _ in fields} >= {"benefits_ta", "steps_ta", "name_ta"}
        for path, values, source in fields:
            per_item = source if isinstance(source, list) else [source]
            assert per_item and all(s in ("official", "translated") for s in per_item), \
                f"{sid}{path}: needs {path.rsplit('.', 1)[-1]}_source"
            assert isinstance(source, str) or len(source) == len(values), f"{sid}{path}: one source per item"


# A community code in brackets at the end ("(BC / MBC / DNC)") is the same in both languages; it may be added
# to an official Tamil name.
_CODES_SUFFIX = re.compile(r"\s*\([A-Z /]+\)$")


def test_official_tamil_is_word_for_word_in_the_saved_official_text():
    """`official` is a promise: the Tamil text is copied from the scheme's saved official text, not written by us."""
    texts: dict[str, str] = {}
    for src in load_sources():
        for sid in src.schemes:
            texts[sid] = texts.get(sid, "") + " " + _norm(src.body)
    official = 0
    for sid in IDS:
        for path, values, source in _tamil_fields(raw(sid)):
            per_item = source if isinstance(source, list) else [source] * len(values)
            for text, src in zip(values, per_item):
                if src == "official":
                    official += 1
                    assert _norm(_CODES_SUFFIX.sub("", text)) in texts[sid], \
                        f"{sid}{path}: marked official but not in the saved text"
    assert official >= 6  # Pudhumai name + 2 steps, SC/ST name, SC benefit sentence, SC contact step


def test_official_check_allows_only_a_code_suffix():
    assert _CODES_SUFFIX.sub("", "போஸ்ட் மெட்ரிக் கல்வி உதவித்தொகை (SC / ST)") == "போஸ்ட் மெட்ரிக் கல்வி உதவித்தொகை"
    tamil_bracket = "திட்டம் (" + "கல்லூரி" + ")"
    assert _CODES_SUFFIX.sub("", tamil_bracket) == tamil_bracket  # Tamil words in brackets are NOT skipped


@pytest.mark.parametrize("change", [
    lambda d: d.pop("benefits_ta_source"),
    lambda d: d["how_to_apply"].pop("steps_ta_source"),
    lambda d: d["who"][0].pop("label_ta_source"),
    lambda d: _cond(d, 1, 0).pop("depends_ta_source"),
    lambda d: d.update(name_ta_source="machine"),
    lambda d: d["how_to_apply"].update(steps_ta_source=["official"]),  # 2 steps, 1 source
    lambda d: d.update(benefits_ta_source=["translated", "official"]),  # 1 text, 2 sources
], ids=["benefits", "steps", "label", "depends", "bad value", "steps list length", "benefits list length"])
def test_missing_or_wrong_ta_source_is_refused(tmp_path, change):
    data = copy.deepcopy(raw())
    change(data)
    with pytest.raises(CatalogError, match="ta_source"):
        load_file(write(tmp_path, data))


def test_contact_step_gets_its_label_from_texts_py():
    """The official Tamil contact list stays exactly as written; the label comes from app/web/texts.py."""
    sc = get_scheme("sc_st_postmatric")
    ta = how_to_apply_steps(sc, "ta")
    assert [s["label"] for s in ta] == [None, "உதவிக்கு அணுகவும்:"]
    assert ta[1]["text"] == sc.how_to_apply.steps_ta[1]  # the quote itself is untouched
    assert [s["label"] for s in how_to_apply_steps(sc, "en")] == [None, "For help, contact:"]
    assert all(s["label"] is None for s in how_to_apply_steps(get_scheme("pudhumai_penn"), "ta"))  # no labels


def test_every_step_label_has_english_and_tamil_text():
    for code in STEP_LABELS:
        assert TEXTS["en"][f"step_label_{code}"] and TAMIL.search(TEXTS["ta"][f"step_label_{code}"])


@pytest.mark.parametrize("labels", [["contact"], [None, "help"]], ids=["wrong length", "unknown code"])
def test_bad_step_labels_are_refused(tmp_path, labels):
    data = copy.deepcopy(raw("sc_st_postmatric"))
    data["how_to_apply"]["step_labels"] = labels
    with pytest.raises(CatalogError, match="step_labels"):
        load_file(write(tmp_path, data))


def test_bank_passbook_is_only_ever_a_reminder():
    for s in all_schemes():
        for d in s.documents_required:
            if d.doc == "bank_passbook":
                assert d.use == "reminder_only"
            if d.use == "checkable":
                assert d.doc in READABLE_DOCS


def test_checkable_documents_feed_the_document_check():
    sc = get_scheme("sc_st_postmatric")
    assert to_engine(sc)["required_documents"] == ["aadhaar", "community", "income", "marksheet"]
    assert {d.doc for d in sc.documents_required if d.use == "reminder_only"} == {"bonafide", "bank_passbook"}


def test_engine_gets_its_old_field_names():
    engine = to_engine(get_scheme("bc_mbc_dnc_postmatric"))
    conds = [c for v in engine["versions"] for c in v["conditions"]]
    assert {c["field"] for c in conds} == {"community", "annual_income", "course_level", None}
    assert any("course_level" in (c.get("when") or {}) for c in conds)
    assert engine["versions"][0]["course_levels"] == ["class_11_12"]


# ---------- profile fields ----------

def test_where_each_profile_field_comes_from():
    assert fields_from("aadhaar") == ["gender"]
    assert fields_from("community") == ["community"]
    assert fields_from("income") == ["annual_family_income"]
    assert fields_from("marksheet") == ["student_level"]
    assert set(ask_user_fields()) == {"school_type", "govt_school_6_12", "college_type", "seat_quota", "ug_course",
                                      "first_graduate", "disability", "class_number", "medium_of_instruction",
                                      "hostel_type", "admitted_via_counselling", "course_stream",
                                      "christian_adi_dravidar"}
    assert PROFILE_FIELDS["admitted_via_counselling"].values == ("yes", "no")
    assert PROFILE_FIELDS["course_stream"].values == ("engineering", "arts_science", "medical", "law", "other")
    assert PROFILE_FIELDS["class_number"].values == tuple(range(1, 13))
    assert PROFILE_FIELDS["medium_of_instruction"].values == ("tamil", "english", "other")
    assert PROFILE_FIELDS["hostel_type"].values == ("paid_college_hostel", "government_hostel", "day_scholar")
    assert PROFILE_FIELDS["christian_adi_dravidar"].values == ("yes", "no")
    assert "stays_in_hostel" not in PROFILE_FIELDS  # replaced by hostel_type
    assert all(f.from_document in (*READABLE_DOCS, ASK_USER) for f in PROFILE_FIELDS.values())


# ---------- the schema refuses mistakes ----------

def _cond(data, version=1, index=0):
    return data["who"][version]["conditions"][index]


BAD_CHANGES = [
    ("unknown profile field in when", lambda d: _cond(d, 1, 0).update(when={"course_lvl": ["pg"]}), "when"),
    ("unknown condition field", lambda d: _cond(d, 1, 1).update(field="sex"), "field"),
    ("unknown field value", lambda d: _cond(d, 1, 1).update(value=["girl"]), "gender"),
    ("unknown student level", lambda d: d["who"][1].update(student_levels=["ug", "phd"]), "student_levels"),
    ("unknown category", lambda d: d["categories"].update(group=["girl"]), "categories.group"),
    ("unknown benefit type", lambda d: d["categories"].update(benefit_type=["stipend"]), "benefit_type"),
    ("unknown doc code", lambda d: d["documents_required"].append({"doc": "passport", "use": "reminder_only"}),
     "documents_required"),
    ("checkable doc the app can't read", lambda d: d["documents_required"].append({"doc": "bonafide", "use": "checkable"}),
     "checkable"),
    ("bank passbook checkable",
     lambda d: d["documents_required"].__setitem__(2, {"doc": "bank_passbook", "use": "checkable"}), "reminder_only"),
    ("unknown key (typo)", lambda d: d.update(benefit_en="x"), "benefit_en"),
    ("missing Tamil name", lambda d: d.pop("name_ta"), "name_ta"),
    ("empty Tamil benefits", lambda d: d.update(benefits_ta="  "), "benefits_ta"),
    ("unofficial source", lambda d: d["sources"].append("https://example.com/scheme"), "official"),
    ("unofficial portal", lambda d: d["how_to_apply"].update(portal_url="https://tnadwscholarship.in"), "official"),
    ("Tamil step missing", lambda d: d["how_to_apply"]["steps_ta"].pop(), "steps_ta"),
    ("unknown channel", lambda d: d["how_to_apply"].update(channel="post_office"), "channel"),
    ("level vs categories", lambda d: d.update(level="school"), "categories.level"),
    ("bad date", lambda d: d.update(catalog_verified_on="5 Dec"), "catalog_verified_on"),
    # the engine's own safety rules still run on catalog files
    ("depends without Tamil", lambda d: _cond(d, 1, 0).pop("depends_ta"), "depends_ta"),
]


@pytest.mark.parametrize("name,change,field", BAD_CHANGES, ids=[b[0] for b in BAD_CHANGES])
def test_invalid_scheme_is_refused_naming_file_and_field(tmp_path, name, change, field):
    data = copy.deepcopy(raw())
    write(tmp_path, data)
    load_file(tmp_path / "pudhumai_penn.yaml")  # the unchanged copy is fine
    change(data)
    with pytest.raises(CatalogError, match=rf"pudhumai_penn\.yaml(.|\n)*{re.escape(field)}"):
        load_file(write(tmp_path, data))


def test_id_must_match_the_file_name(tmp_path):
    data = raw()
    (tmp_path / "other.yaml").write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
    with pytest.raises(CatalogError, match="other.yaml.*file name"):
        load_catalog(tmp_path)


def test_broken_yaml_is_refused(tmp_path):
    (tmp_path / "x.yaml").write_text("id: [unclosed\n", encoding="utf-8")
    with pytest.raises(CatalogError, match="x.yaml: not valid YAML"):
        load_catalog(tmp_path)


# ---------- browsing by category ----------

def ids(schemes) -> set:
    return {s.id for s in schemes}


def test_schemes_by_category():
    assert ids(schemes_by_category()) == IDS
    assert ids(schemes_by_category(level="school")) == {"bc_mbc_dnc_postmatric", "sc_st_postmatric",
                                                         "sc_prematric_9_10", "pm_yasasvi_prematric", "adw_girls_incentive"}
    assert ids(schemes_by_category(level="iti_diploma")) == IDS - {"first_graduate_fee_concession",
                                                                   "sc_prematric_9_10", "pm_yasasvi_prematric", "adw_girls_incentive"}
    assert ids(schemes_by_category(group="first_graduate")) == {"first_graduate_fee_concession"}
    assert ids(schemes_by_category(group="girls")) == {"pudhumai_penn", "pm_yasasvi_prematric", "adw_girls_incentive"}
    assert ids(schemes_by_category(group="sc_st", level="college")) == {"sc_st_postmatric",
                                                                        "higher_education_special_scholarship"}
    assert ids(schemes_by_category(benefit_type="monthly_support")) == {"pudhumai_penn", "tamizh_pudhalvan"}
    assert ids(schemes_by_category(group="all")) == {"tamizh_pudhalvan"}
    assert ids(schemes_by_category(benefit_type="hostel")) == {"bc_mbc_dnc_postmatric",
                                                                "higher_education_special_scholarship"}
    assert ids(schemes_by_category(group="girls", benefit_type="exam_fee")) == set()
    assert ids(schemes_by_category(group="minority")) == set()  # a real category with no scheme yet


def test_schemes_by_category_refuses_a_typo():
    with pytest.raises(ValueError, match="group"):
        schemes_by_category(group="girl")
    with pytest.raises(ValueError, match="level"):
        schemes_by_category(level="College")


def test_paused_schemes_are_hidden_unless_asked(monkeypatch):
    real = load_catalog()
    paused = {**real, "pudhumai_penn": real["pudhumai_penn"].model_copy(update={"status": "paused"})}
    monkeypatch.setattr(catalog, "default_catalog", lambda: paused)
    assert ids(schemes_by_category(group="girls")) == {"pm_yasasvi_prematric", "adw_girls_incentive"}
    assert ids(schemes_by_category(group="girls", include_paused=True)) == {"pudhumai_penn", "pm_yasasvi_prematric",
                                                                         "adw_girls_incentive"}


# ---------- mode (browse_only / browse_and_check) and drafts ----------

def school_only(data: dict) -> dict:
    """pudhumai_penn turned into a scheme only for school students (class 9-10)."""
    data = copy.deepcopy(data)
    data["who"] = [data["who"][0] | {"student_levels": ["class_9_10"]}]
    data.update(level="school", categories=data["categories"] | {"level": ["school"]})
    return data


def test_existing_schemes_offer_the_check():
    browse_only = {"first_graduate_fee_concession", "sc_prematric_9_10", "pm_yasasvi_prematric", "adw_girls_incentive"}
    assert {s.id for s in all_schemes() if s.mode == "browse_only"} == browse_only
    assert all(catalog.can_check(sid) for sid in IDS - browse_only)
    assert not catalog.can_check("first_graduate_fee_concession")
    assert not catalog.can_check("no_such_scheme")


def test_scheme_only_for_school_students_must_be_browse_only(tmp_path):
    """School students are usually under 18: DPDP needs verifiable parental consent, so no upload / check."""
    data = school_only(raw())
    with pytest.raises(CatalogError, match="mode: a scheme only for school students"):
        load_file(write(tmp_path, data))
    data["mode"] = "browse_only"
    with pytest.raises(CatalogError, match="every document is reminder_only"):  # still has checkable documents
        load_file(write(tmp_path, data))
    data["documents_required"] = [{"doc": d["doc"], "use": "reminder_only"} for d in data["documents_required"]]
    assert load_file(write(tmp_path, data)).mode == "browse_only"


def test_mode_is_required_and_fixed(tmp_path):
    data = copy.deepcopy(raw())
    data["mode"] = "check_only"
    with pytest.raises(CatalogError, match="mode"):
        load_file(write(tmp_path, data))
    data.pop("mode")
    with pytest.raises(CatalogError, match="mode"):
        load_file(write(tmp_path, data))


def test_browse_only_scheme_is_never_checked(monkeypatch):
    """POST /api/report (known_scheme) refuses a browse_only scheme even though its rules load."""
    from app.agent import graph
    real = load_catalog()
    browse = {**real, "pudhumai_penn": real["pudhumai_penn"].model_copy(update={"mode": "browse_only"})}
    monkeypatch.setattr(catalog, "default_catalog", lambda: browse)
    assert not catalog.can_check("pudhumai_penn")
    assert not graph.known_scheme("pudhumai_penn")
    assert graph.known_scheme("sc_st_postmatric")


def test_drafts_are_never_loaded(tmp_path):
    rules = tmp_path / "rules"
    (rules / "drafts").mkdir(parents=True)
    write(rules, raw())
    draft = copy.deepcopy(raw("sc_st_postmatric")) | {"draft": True, "drafted_by": "ai"}
    write(rules / "drafts", draft)
    assert set(load_catalog(rules)) == {"pudhumai_penn"}  # rules/drafts/ is not read
    # a draft copied into rules/ by mistake is refused, not loaded
    write(rules, draft)
    with pytest.raises(CatalogError, match="sc_st_postmatric.yaml: still a draft"):
        load_catalog(rules)


def test_the_real_catalog_ignores_rules_drafts():
    assert set(load_catalog()) == IDS
    assert all(not s.draft for s in all_schemes())


def test_ai_drafted_condition_is_allowed_after_review(tmp_path):
    data = copy.deepcopy(raw()) | {"drafted_by": "ai"}
    _cond(data, 1, 0)["drafted_by"] = "ai"
    assert load_file(write(tmp_path, data)).drafted_by == "ai"
    _cond(data, 1, 0)["drafted_by"] = "gemini"
    with pytest.raises(CatalogError, match="drafted_by"):
        load_file(write(tmp_path, data))


# ---------- latest_update (a newer official document shown next to the main page) ----------

def test_latest_update_is_shown_with_its_date():
    lu = get_scheme("tamizh_pudhalvan").latest_update
    assert lu.as_of == "2026-27" and lu.source_url.endswith("swwe_e_pn_2026_27.pdf")
    assert get_scheme("tamizh_pudhalvan").sources[0].endswith("230_Ex_II_1_2024.pdf")  # the Gazette is the main page
    assert get_scheme("pudhumai_penn").latest_update is None  # optional


def test_latest_update_must_be_one_of_the_sources(tmp_path):
    data = copy.deepcopy(raw("tamizh_pudhalvan"))
    data["latest_update"]["source_url"] = "https://tnsocialwelfare.tn.gov.in/other-page"
    with pytest.raises(CatalogError, match="latest_update.source_url must be one of"):
        load_file(write(tmp_path, data))
    data["latest_update"].pop("as_of")
    with pytest.raises(CatalogError, match="as_of"):
        load_file(write(tmp_path, data))


def test_new_questions_have_english_and_tamil_text():
    for lang in ("en", "ta"):
        t = TEXTS[lang]
        assert t["counselling_label"] and t["course_stream_label"]
        assert set(t["course_streams"]) == set(PROFILE_FIELDS["course_stream"].values)
    assert "TNEA" in TEXTS["en"]["counselling_label"] and TAMIL.search(TEXTS["ta"]["counselling_label"])
    assert all(TAMIL.search(v) for v in TEXTS["ta"]["course_streams"].values())


def test_first_graduate_benefit_rows_are_quoted_as_written():
    s = get_scheme("first_graduate_fee_concession")
    quotes = [c.source_quote for c in s.benefits_sources]
    for row in ("1 Government Government 2000", "2 Government Aided Govt. Aided 4000 Self-Financing 25000",
                "3 Self-Financing Non-Accredited 25000 Accredited 27500",
                "4 Anna University Non Self-Financing 12000 Self-Financing 20000",
                "5 CECRI, Karaikudi Govt. of India 15000", "6 Handloom Govt. of India 8000"):
        assert row in quotes
    assert len(s.benefits_en) == len(s.benefits_ta) == 7


# ---------- notes (official remarks that are not rules) ----------

def test_notes_are_never_verified_and_quotes_are_checked():
    s = get_scheme("higher_education_special_scholarship")
    assert [n.source_type for n in s.notes] == ["scanned_ocr"]
    assert all(n.status == "needs_confirmation" for n in s.notes)
    bad = raw("higher_education_special_scholarship")
    bad["notes"][0]["status"] = "verified"
    with pytest.raises(ValidationError):
        Scheme.model_validate(bad)


def test_hostel_proof_is_reminder_only_and_no_photo():
    s = get_scheme("higher_education_special_scholarship")
    docs = {d.doc: d.use for d in s.documents_required}
    assert docs["hostel_proof"] == "reminder_only" and "photo" not in docs
    assert s.mode == "browse_and_check" and s.documents_status == "needs_confirmation"


def test_sc_prematric_is_browse_only_with_notes_and_contact_step():
    s = get_scheme("sc_prematric_9_10")
    assert s.mode == "browse_only" and not catalog.can_check("sc_prematric_9_10")
    assert all(d.use == "reminder_only" for d in s.documents_required)
    assert s.how_to_apply.step_labels == [None, "contact"]
    assert len(s.notes) == 2 and all(n.status == "needs_confirmation" for n in s.notes)
    assert s.benefits_en[2].startswith("As per national guidelines")


def test_pm_yasasvi_documents_note_and_unconfirmed_channel():
    s = get_scheme("pm_yasasvi_prematric")
    assert [d.doc for d in s.documents_required] == ["bank_passbook"] and s.documents_status == "needs_confirmation"
    assert s.documents_note_en == "The official page doesn't list documents. Ask your school headmaster."
    assert s.documents_note_ta_source == "translated"
    assert s.how_to_apply.channel == "unconfirmed" and s.how_to_apply.step_labels == ["contact"]


def test_documents_note_needs_all_three_parts():
    bad = raw("pm_yasasvi_prematric")
    del bad["documents_note_ta"]
    with pytest.raises(ValidationError, match="documents_note"):
        Scheme.model_validate(bad)


def test_girls_incentive_documents_verified_and_amount_not_invented():
    s = get_scheme("adw_girls_incentive")
    assert s.documents_status == "verified" and all(d.use == "reminder_only" for d in s.documents_required)
    assert {d.doc for d in s.documents_required} == {"community", "bonafide", "bank_passbook"}
    assert "doesn't state the amount" in s.benefits_en[0] and s.categories.benefit_type == ["scholarship"]
