"""Milestone 4 Stage A: browse all schemes (/schemes, /schemes/<id>) and the "who can apply" sentences."""
import copy
import html

import pytest
from fastapi.testclient import TestClient

from app import main
from app.schemes.catalog import all_schemes, get_scheme
from app.schemes.schema import Scheme
from app.schemes.who_text import _rupees, who_can_apply, who_line
from app.web.texts import TEXTS

ACTIVE = [s for s in all_schemes() if s.status == "active"]
LANGS = ("en", "ta")


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


def _name(s, lang):
    return s.name_ta if lang == "ta" else s.name_en


def _keys(d, prefix=""):
    """Every nested key path of a dict, so EN and TA can be compared."""
    out = set()
    for k, v in d.items():
        out.add(prefix + str(k))
        if isinstance(v, dict):
            out |= _keys(v, f"{prefix}{k}.")
    return out


def test_browse_texts_have_same_nested_keys():
    for block in ("who", "browse"):
        assert _keys(TEXTS["en"][block]) == _keys(TEXTS["ta"][block])


# ---------- the list page ----------

@pytest.mark.parametrize("lang", LANGS)
def test_list_shows_every_active_scheme(client, lang):
    r = client.get(f"/schemes?lang={lang}")
    assert r.status_code == 200 and f'lang="{lang}"' in r.text
    text = html.unescape(r.text)
    assert text.count('class="scheme-card') == len(ACTIVE)
    b = TEXTS[lang]["browse"]
    for s in ACTIVE:
        assert _name(s, lang) in text
        assert f'href="/schemes/{s.id}?lang={lang}"' in text
        assert who_line(s, lang) in text
    assert b["mode_badge"]["browse_and_check"] in text and b["mode_badge"]["browse_only"] in text


def test_paused_schemes_are_hidden(client, monkeypatch):
    paused = ACTIVE[0].model_copy(update={"status": "paused"})
    monkeypatch.setattr("app.web.routes.all_schemes", lambda: [paused] + ACTIVE[1:])
    r = client.get("/schemes")
    assert f'data-scheme="{paused.id}"' not in r.text
    assert r.text.count('class="scheme-card') == len(ACTIVE) - 1


def _ids(client, query):
    text = client.get("/schemes?" + query).text
    return {s.id for s in ACTIVE if f'data-scheme="{s.id}"' in text}


@pytest.mark.parametrize("param, key, value", [
    ("level", "level", "school"), ("level", "level", "college"), ("level", "level", "iti_diploma"),
    ("group", "group", "girls"), ("group", "group", "sc_st"), ("group", "group", "bc_mbc_dnc"),
    ("group", "group", "first_graduate"), ("benefit", "benefit_type", "monthly_support"),
    ("benefit", "benefit_type", "scholarship"),
])
def test_each_filter(client, param, key, value):
    expected = {s.id for s in ACTIVE if value in getattr(s.categories, key)}
    assert _ids(client, f"{param}={value}") == expected


def test_filters_combine_and_stay_in_the_url(client):
    expected = {s.id for s in ACTIVE if "girls" in s.categories.group and "college" in s.categories.level}
    assert expected and _ids(client, "group=girls&level=college") == expected
    r = client.get("/schemes?lang=en&group=girls&level=college")
    # The selects keep the choice, and the language toggle keeps the filters (shareable links).
    assert '<option value="girls" selected>' in r.text and '<option value="college" selected>' in r.text
    assert 'href="/schemes?level=college&amp;group=girls&amp;lang=ta"' in r.text


def test_unknown_filter_values_are_ignored(client):
    assert _ids(client, "level=bogus&group=<script>&benefit=x") == {s.id for s in ACTIVE}


@pytest.mark.parametrize("q, expected", [
    ("pudhumai", {"pudhumai_penn"}), ("PUDHUMAI  penn", {"pudhumai_penn"}), ("pudhumaipenn", {"pudhumai_penn"}),
    ("புதுமை", {"pudhumai_penn"}),          # Tamil name
    ("தமிழ் புதல்வன்", {"tamizh_pudhalvan"}),
])
def test_search_english_and_tamil_names(client, q, expected):
    assert _ids(client, "q=" + q) == expected


def test_search_works_in_both_page_languages(client):
    assert _ids(client, "lang=ta&q=Pudhumai") == {"pudhumai_penn"}
    assert _ids(client, "lang=en&q=புதுமை") == {"pudhumai_penn"}


@pytest.mark.parametrize("lang", LANGS)
def test_no_match_message(client, lang):
    r = client.get(f"/schemes?lang={lang}&q=zzzz-no-such-scheme")
    assert 'class="scheme-card' not in r.text
    assert 'id="no-match"' in r.text and TEXTS[lang]["browse"]["no_match"] in r.text


def test_list_works_without_javascript(client):
    text = client.get("/schemes").text
    assert '<form id="filters" method="get" action="/schemes"' in text
    assert 'type="submit"' in text and 'name="q"' in text


# ---------- the detail page ----------

@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("scheme", ACTIVE, ids=lambda s: s.id)
def test_detail_page_renders(client, scheme, lang):
    r = client.get(f"/schemes/{scheme.id}?lang={lang}")
    assert r.status_code == 200
    text = html.unescape(r.text)
    b = TEXTS[lang]["browse"]
    assert _name(scheme, lang) in text
    for title in ("who_title", "benefits_title", "documents_title", "how_title", "sources_title"):
        assert b[title] in text
    for v in who_can_apply(scheme, lang):
        assert v["label"] in text
        for line in v["sentences"]:
            assert line in text
        for item in v["to_confirm"]:
            assert item["text"] in text and (item["depends"] is None or item["depends"] in text)
        if v["to_confirm"]:
            assert b["to_confirm_title"] in text
    for url in scheme.sources:
        assert url in text
    for d in scheme.documents_required:
        assert b["doc_names"][d.doc] in text
    assert f'href="/schemes/{scheme.id}?lang={"ta" if lang == "en" else "en"}"' in text  # language toggle


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("scheme", ACTIVE, ids=lambda s: s.id)
def test_check_button_only_for_browse_and_check(client, scheme, lang):
    text = client.get(f"/schemes/{scheme.id}?lang={lang}").text
    has_button = "data-check-btn" in text or TEXTS[lang]["browse"]["check_btn"] in text
    if scheme.mode == "browse_only":
        assert not has_button and f"scheme={scheme.id}" not in text
        assert 'class="info-only' in text
    else:
        assert has_button and f'href="/?lang={lang}&amp;scheme={scheme.id}#step1"' in text


def test_documents_checkable_vs_bring_and_note(client):
    text = client.get("/schemes/higher_education_special_scholarship").text
    assert text.count('class="doc-checkable') == 2  # community, income
    assert text.count('class="doc-bring') == 3      # bonafide, hostel proof, bank passbook
    pm = get_scheme("pm_yasasvi_prematric")
    assert pm.documents_note_en in html.unescape(client.get("/schemes/pm_yasasvi_prematric").text)
    verified = client.get("/schemes/sc_st_postmatric").text  # official list: no "not confirmed" line
    assert 'class="docs-note' not in verified


def test_how_to_apply_shows_contact_label(client):
    s = next(s for s in ACTIVE if s.how_to_apply.step_labels and "contact" in s.how_to_apply.step_labels)
    for lang in LANGS:
        assert TEXTS[lang]["step_label_contact"] in client.get(f"/schemes/{s.id}?lang={lang}").text


def test_good_to_know_notes_and_source_dates(client):
    s = next(s for s in ACTIVE if s.notes)
    text = html.unescape(client.get(f"/schemes/{s.id}").text)
    assert TEXTS["en"]["browse"]["good_to_know"] in text
    for n in s.notes:
        assert n.text_en in text
    from app.web.routes import _source_dates
    for src in _source_dates(s):
        assert TEXTS["en"]["browse"]["checked_on"].replace("{date}", src["date"]) in text


def test_unknown_or_paused_scheme_is_404(client, monkeypatch):
    assert client.get("/schemes/no_such_scheme").status_code == 404
    paused = get_scheme("pudhumai_penn").model_copy(update={"status": "paused"})
    monkeypatch.setattr("app.web.routes.get_scheme", lambda sid: paused)
    assert client.get("/schemes/pudhumai_penn").status_code == 404


def test_browse_only_college_scheme_is_not_called_school(client):
    text = client.get("/schemes/first_graduate_fee_concession").text
    assert TEXTS["en"]["browse"]["mode_badge"]["browse_only_other"] in text
    assert "(school students)" not in text


# ---------- "who can apply" comes only from the rules ----------

def test_who_text_follows_the_rules_not_any_other_text():
    """Change only a rule's value: the sentence changes. Change names / benefits: the sentences don't."""
    s = get_scheme("sc_st_postmatric")
    before = who_can_apply(s, "en")
    data = s.model_dump()
    data.update(name_en="X", department_en="Z", how_to_apply={**data["how_to_apply"], "steps_en": ["Y"] * len(data["how_to_apply"]["steps_en"])})
    assert who_can_apply(Scheme.model_validate(data), "en") == before
    for v in data["who"]:
        for c in v["conditions"]:
            if c["field"] == "annual_family_income":
                c["value"] = 300000
    after = who_can_apply(Scheme.model_validate(data), "en")
    assert any("₹3,00,000" in line for v in after for line in v["sentences"])
    assert not any("₹2,50,000" in line for v in after for line in v["sentences"])


def test_needs_confirmation_goes_to_to_confirm():
    s = get_scheme("pudhumai_penn")
    college = next(v for v in who_can_apply(s, "en") if v["to_confirm"])
    assert "Your gender must be female." in college["sentences"]
    assert "If your course is PG degree: not confirmed yet." in [i["text"] for i in college["to_confirm"]]
    # Turning a verified rule into needs_confirmation moves its sentence.
    data = copy.deepcopy(s.model_dump())
    for v in data["who"]:
        for c in v["conditions"]:
            if c["code"] == "gender":
                c["status"] = "needs_confirmation"
    moved = next(v for v in who_can_apply(Scheme.model_validate(data), "en") if v["to_confirm"])
    assert "Your gender must be female." not in moved["sentences"]
    assert "Your gender must be female." in [i["text"] for i in moved["to_confirm"]]


def test_sentences_are_deterministic_and_complete():
    for s in ACTIVE:
        for lang in LANGS:
            first = who_can_apply(s, lang)
            assert first == who_can_apply(s, lang)
            for v in first:
                for line in v["sentences"] + [i["text"] for i in v["to_confirm"]]:
                    assert line.endswith(".") and "{" not in line and "None" not in line


def test_case_splits_are_joined_and_always_true_ifs_dropped():
    lines = who_can_apply(get_scheme("sc_st_postmatric"), "en")[1]["sentences"]
    assert lines == ["Your community must be SC or ST.",
                     "Your annual family income must not be more than ₹2,50,000."]


def test_unanswered_fallback_rules_are_not_shown():
    # bc_mbc_dnc: `when: {ug_course: [null]}` / `seat_quota: [null]` are the engine's "not answered" fallbacks.
    college = who_can_apply(get_scheme("bc_mbc_dnc_postmatric"), "en")[1]
    for item in college["sentences"] + [i["text"] for i in college["to_confirm"]]:
        assert "None" not in item
    assert len(college["to_confirm"]) == 2


def test_tamil_sentences_use_tamil_templates():
    lines = who_can_apply(get_scheme("sc_st_postmatric"), "ta")[1]["sentences"]
    assert lines[0] == "உங்கள் சமூகம் SC அல்லது ST ஆக இருக்க வேண்டும்."


def test_rupees_format():
    assert _rupees(250000) == "₹2,50,000" and _rupees(1000) == "₹1,000" and _rupees(500) == "₹500"
    assert _rupees(12500000) == "₹1,25,00,000"


def test_who_line_shows_gender_and_community_only_when_certain():
    assert who_line(get_scheme("pudhumai_penn"), "en") == "For: College (ITI / Diploma / UG / PG) · Gender: Female"
    # Higher Education Special: BC students can qualify as Christian Adi Dravidar, so no "Community: SC, ST".
    assert "Community" not in who_line(get_scheme("higher_education_special_scholarship"), "en")


# ---------- home page ----------

@pytest.mark.parametrize("lang", LANGS)
def test_home_has_two_entry_points(client, lang):
    text = client.get(f"/?lang={lang}").text
    b = TEXTS[lang]["browse"]
    assert f'href="/schemes?lang={lang}" id="browse-link"' in text
    assert 'href="#step1" id="check-link"' in text and b["home_check"] in text


@pytest.mark.parametrize("lang, label", [("en", "🔎 Browse schemes ({n})"), ("ta", "🔎 திட்டங்களைப் பார்க்க ({n})")])
def test_home_browse_button_counts_schemes_from_the_catalog(client, lang, label, monkeypatch):
    assert TEXTS[lang]["browse"]["home_browse"] == label
    n = sum(s.status == "active" for s in all_schemes())
    button = client.get(f"/?lang={lang}").text.split('id="browse-link"')[1].split("</a>")[0]
    assert label.replace("{n}", str(n)) in button and "{n}" not in button
    # N follows the catalog: one scheme fewer -> the button says so
    from app.web import routes
    monkeypatch.setattr(routes, "all_schemes", lambda: all_schemes()[1:])
    button = client.get(f"/?lang={lang}").text.split('id="browse-link"')[1].split("</a>")[0]
    assert label.replace("{n}", str(n - 1)) in button


# ---------- Tamil word for transgender: திருநர் everywhere ----------

OLD_WORD = "திருநங்கை"
# The OCR reader still recognises the old word on a printed card; that pattern is the one allowed use.
OCR_EXCEPTION = ("app/extract/fields.py", '("transgender", r"\\btransgender\\b|திருநர்|திருநங்கை")')


def test_old_tamil_word_for_transgender_is_gone():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    found = []
    for folder in ("app", "rules", "docs", "data", "eval", "scripts", "tests"):
        for path in (root / folder).rglob("*"):
            if path.suffix not in (".py", ".yaml", ".html", ".md", ".txt", ".json", ".js", ".css") or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
                if OLD_WORD in line and rel != "tests/test_browse.py" and not (
                        rel == OCR_EXCEPTION[0] and OCR_EXCEPTION[1] in line):
                    found.append(f"{rel}: {line.strip()}")
    assert not found, found
    assert TEXTS["ta"]["genders"]["transgender"] == "திருநர் (Transgender)"


def test_ocr_reads_both_tamil_words_for_transgender():
    from app.extract.fields import _GENDER
    import re
    pattern = dict(_GENDER)["transgender"]
    assert re.search(pattern, "பாலினம்: திருநர்") and re.search(pattern, OLD_WORD)


@pytest.mark.parametrize("lang", LANGS)
def test_rendered_pages_use_new_word(client, lang):
    for url in ["/", "/schemes"] + [f"/schemes/{s.id}" for s in ACTIVE]:
        assert OLD_WORD not in client.get(f"{url}?lang={lang}").text


# ---------- findable on Google ----------

def _head(text):
    return text.split("</head>")[0]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("scheme", ACTIVE, ids=lambda s: s.id)
def test_scheme_page_title_and_description(client, scheme, lang):
    from app.web.routes import meta_description
    head = html.unescape(_head(client.get(f"/schemes/{scheme.id}?lang={lang}").text))
    title = TEXTS[lang]["browse"]["seo_title"].replace("{name}", _name(scheme, lang))
    assert f"<title>{title}</title>" in head
    desc = meta_description(scheme, lang)
    assert f'<meta name="description" content="{desc}">' in head
    assert 0 < len(desc) <= 160 and desc.startswith(who_line(scheme, lang)[:20])
    if lang == "ta":
        assert any(0x0B80 <= ord(ch) <= 0x0BFF for ch in desc)  # in the page's language


def test_description_comes_from_who_text_and_benefit():
    from app.web.routes import meta_description
    s = get_scheme("tamizh_pudhalvan")  # short enough to be whole
    assert meta_description(s, "en") == f"{who_line(s, 'en')}. {s.benefits_en}"
    long = get_scheme("bc_mbc_dnc_postmatric")
    d = meta_description(long, "en")
    assert d.endswith("…") and len(d) <= 160


@pytest.mark.parametrize("url", ["/", "/schemes", "/schemes/pudhumai_penn", "/privacy"])
def test_hreflang_links(client, url):
    head = _head(client.get(url + "?lang=ta").text)
    for lang in LANGS:
        assert f'<link rel="alternate" hreflang="{lang}" href="http://testserver{url}?lang={lang}">' in head
    assert f'hreflang="x-default" href="http://testserver{url}?lang=en"' in head


def test_hreflang_keeps_filters(client):
    head = _head(client.get("/schemes?group=girls").text)
    assert 'hreflang="ta" href="http://testserver/schemes?group=girls&amp;lang=ta"' in head


def test_sitemap_lists_every_page_in_both_languages(client):
    import xml.etree.ElementTree as ET
    r = client.get("/sitemap.xml")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text for e in ET.fromstring(r.content).findall("s:url/s:loc", ns)]
    expected = [f"http://testserver/{p}?lang={lang}" for p in ["", "schemes"] + [f"schemes/{s.id}" for s in ACTIVE]
                for lang in LANGS]
    assert sorted(locs) == sorted(expected)
    for loc in locs:  # every listed page really exists
        assert client.get(loc.replace("http://testserver", "")).status_code == 200


def test_robots_points_to_sitemap(client):
    r = client.get("/robots.txt")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    assert "Sitemap: http://testserver/sitemap.xml" in r.text
    assert "Disallow: /api/" in r.text and "User-agent: *" in r.text


# ---------- text keys never clash with dict methods (Jinja reads t.clear as dict.clear) ----------

DICT_METHODS = {name for name in dir(dict) if not name.startswith("_")}  # clear, items, keys, values, get, ...


def _all_key_paths(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield f"{path}.{k}", k
            yield from _all_key_paths(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _all_key_paths(v, f"{path}[{i}]")


def test_no_text_key_is_a_dict_method_name():
    assert {"clear", "items", "keys", "values", "get", "update", "pop", "copy", "setdefault"} <= DICT_METHODS
    clashes = [path for lang, texts in TEXTS.items() for path, key in _all_key_paths(texts, lang) if key in DICT_METHODS]
    assert clashes == []


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_schemes_page_never_shows_a_python_method(client, lang):
    for url in (f"/schemes?lang={lang}", f"/schemes?lang={lang}&level=college", f"/schemes?lang={lang}&q=zzzz"):
        page = client.get(url).text
        assert "built-in method" not in page and "<bound method" not in page
    filtered = html.unescape(client.get(f"/schemes?lang={lang}&level=college").text)
    assert TEXTS[lang]["browse"]["clear_filters"] in filtered


# ---------- honest heading: "Schemes we've checked (N)" + request a scheme ----------

@pytest.mark.parametrize("lang, heading, title", [
    ("en", "Schemes we've checked ({n})", "Tamil Nadu student schemes we've checked ({n}) | Thittam Ready"),
    ("ta", "நாங்கள் சரிபார்த்த திட்டங்கள் ({n})", "நாங்கள் சரிபார்த்த தமிழ்நாடு மாணவர் திட்டங்கள் ({n}) | Thittam Ready"),
])
def test_heading_counts_checked_schemes_from_the_catalog(client, lang, heading, title):
    n = str(sum(s.status == "active" for s in all_schemes()))
    for url in (f"/schemes?lang={lang}", f"/schemes?lang={lang}&level=school"):  # filters don't change N
        page = html.unescape(client.get(url).text)
        assert f">{heading.replace('{n}', n)}</h1>" in page
        assert f"<title>{title.replace('{n}', n)}</title>" in page
        desc = page.split('<meta name="description" content="')[1].split('"')[0]
        assert desc == TEXTS[lang]["browse"]["seo_list_description"].replace("{n}", n) and n in desc
        assert len(desc) <= 160
    assert "All schemes" not in html.unescape(client.get(f"/schemes?lang={lang}").text)


@pytest.mark.parametrize("lang", ["en", "ta"])
def test_request_a_scheme_link(client, lang):
    from app.config import get_settings
    b = TEXTS[lang]["browse"]
    page = html.unescape(client.get(f"/schemes?lang={lang}").text)
    more = page.split('id="more-coming"')[1].split("</p>")[0]
    assert b["more_coming"] in more and b["request_link"] in more
    assert f'href="mailto:{get_settings().grievance_email}?subject=Scheme%20request"' in more


def test_request_texts():
    assert TEXTS["en"]["browse"]["more_coming"] == "More schemes are being added. Don't see yours?"
    assert TEXTS["en"]["browse"]["request_link"] == "Request a scheme."
    assert TEXTS["en"]["browse"]["request_subject"] == TEXTS["ta"]["browse"]["request_subject"] == "Scheme request"
