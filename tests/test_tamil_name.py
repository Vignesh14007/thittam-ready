"""Phase 3: Tamil-aware name matcher. All names are made up / common first names, no real people."""
import pytest

from app.matching.tamil_name import (
    CHECK_SCORE, MATCH_SCORE, compare_names, is_cross_script, is_short_form, name_tokens, normalise_name, sound_key, status_for,
    transliterate_tamil,
)

# (name a, name b, allowed statuses). 30 labelled pairs.
PAIRS = [
    # --- the cases from the Phase 3 brief ---
    ("S. Vignesh", "Vignesh S", {"match"}),
    ("VIGNESH.S", "S VIGNESH", {"match"}),
    ("S Vignesh", "Vignesh Selvam", {"match"}),
    ("Vignesh", "Vigneshwaran", {"check"}),
    ("Mohamed", "Mohammed", {"check", "match"}),
    ("Vignesh S", "Ramesh S", {"mismatch"}),
    ("விக்னேஷ்", "Vignesh", {"check", "match"}),
    # --- format only: order, dots, commas, case, titles ---
    ("R. Priya", "PRIYA R", {"match"}),
    ("A.R. Divya", "Divya A R", {"match"}),
    ("Lakshmi, M", "m lakshmi", {"match"}),
    ("Selvi. P. Priya", "Priya P", {"match"}),
    ("Thiru K Karthik", "Karthik K", {"match"}),
    ("Senthil Kumar", "Senthilkumar", {"match"}),
    ("Arun Kumar S", "S. Arunkumar", {"match"}),
    # --- Tamil script ---
    ("எஸ். விக்னேஷ்", "Vignesh S", {"match"}),
    ("செ. விக்னேஷ்", "S. Vignesh", {"match"}),
    ("முருகன்", "Murugan", {"match"}),
    ("சரண்யா", "Saranya", {"match"}),
    ("தமிழ்செல்வி", "Tamilselvi", {"match"}),
    ("விக்னேஷ்", "Ramesh", {"check"}),           # different scripts: never worse than check
    # --- spelling variants ---
    ("Dinesh", "Dhinesh", {"match"}),
    ("Sathish Kumar", "Satheesh Kumar", {"match"}),
    ("Gowtham", "Gautham", {"match"}),
    ("Vigneswaran S", "Vigneshwaran S", {"match"}),
    # --- should be checked by a person ---
    ("Vignesh", "Vignesh S", {"check"}),          # an initial is missing
    ("Priya S", "Priya R", {"check"}),            # different initial
    ("Vignesh Kumar", "Vignesh", {"check"}),      # a word is missing
    ("Suresh", "Sureshkumar", {"check"}),         # short form
    # --- clearly different people ---
    ("Priya", "Divya", {"mismatch"}),
    ("Karthik", "Kavitha", {"mismatch"}),
    ("Arun Kumar", "Anitha", {"mismatch"}),
    ("Mohan R", "Murugan R", {"mismatch"}),
]


@pytest.mark.parametrize("a, b, allowed", PAIRS)
def test_labelled_pairs(a, b, allowed):
    m = compare_names(a, b)
    assert m.status in allowed, f"{a!r} vs {b!r}: {m}"
    assert compare_names(b, a).status == m.status  # order of the two names doesn't matter


def test_at_least_25_pairs():
    assert len(PAIRS) >= 25


@pytest.mark.parametrize("name, expected", [
    ("S. Vignesh", "S VIGNESH"),
    ("VIGNESH.S", "VIGNESH S"),
    ("  vignesh ,  s  ", "VIGNESH S"),
    ("விக்னேஷ்", "VIKNESH"),
    ("எஸ். விக்னேஷ்", "S VIKNESH"),
    ("Selvi. Priya", "PRIYA"),          # "Selvi." is a title (Miss) ...
    ("Selvi", "SELVI"),                 # ... but "Selvi" alone is a name
    ("", ""),
    (None, ""),
])
def test_normalise(name, expected):
    assert normalise_name(name) == expected


def test_tamil_transliteration():
    assert transliterate_tamil("முருகன்") == "MURUKAN"
    assert transliterate_tamil("கார்த்திக்") == "KARTHTHIK"
    assert transliterate_tamil("அழகு") == "AZHAKU"


def test_tamil_initial_needs_a_dot():
    assert name_tokens("செ. ரவி") == ["S", "RAVI"]      # one syllable + dot = initial
    assert name_tokens("ரவி. செல்வம்")[0] == "RAVI"    # two syllables: a word, even with a dot


def test_sound_key():
    assert sound_key("VIGNESH") == sound_key("VIKNESH")
    assert sound_key("MOHAMMED") == sound_key("MOHAMED")
    assert sound_key("THAMIZHSELVI") == sound_key("TAMILSELVI")


def test_score_bands_and_reason():
    assert status_for(MATCH_SCORE) == "match"
    assert status_for(MATCH_SCORE - 1) == "check"
    assert status_for(CHECK_SCORE) == "check"
    assert status_for(CHECK_SCORE - 1) == "mismatch"
    m = compare_names("S Vignesh", "Vignesh Selvam")
    assert m.score >= MATCH_SCORE and m.reason == "initial_matches_word"
    assert compare_names("Vignesh", "Vigneshwaran").reason == "short_form"
    assert compare_names("Vignesh S", "Ramesh S").reason == "different_names"
    assert compare_names("விக்னேஷ்", "Vignesh").reason == "tamil_script"


def test_empty_name_is_mismatch():
    assert compare_names("", "Vignesh") == compare_names("Vignesh", None)
    assert compare_names("", "Vignesh").reason == "name_missing"


# ---------- safety floors: "check" instead of "mismatch" ----------

@pytest.mark.parametrize("a, b", [
    ("விக்னேஷ்", "Ramesh"),
    ("முகமது இஸ்மாயில்", "Mohamed Ismail"),   # Tamil writes the Arabic "h" as க (k)
    ("ரமேஷ் S", "Karthik"),                   # mixed Tamil + initial still counts as Tamil script
])
def test_cross_script_is_never_a_mismatch(a, b):
    m = compare_names(a, b)
    assert (m.status, m.reason, m.score) == ("check", "cross_script", CHECK_SCORE)
    assert compare_names(b, a) == m


@pytest.mark.parametrize("a, b", [
    ("விக்னேஷ்", "ரமேஷ்"),   # both Tamil
    ("Vignesh S", "Ramesh S"),  # both English letters
])
def test_same_script_can_still_be_a_mismatch(a, b):
    assert compare_names(a, b).status == "mismatch"
    assert not is_cross_script(a, b)


@pytest.mark.parametrize("a, b", [
    ("Divya Bharathi", "Divya"),
    ("Divya Bharathi Kannan", "DIVYA"),
    ("Divya Bharathi Kannan", "K. Divya"),      # an initial may stand for a word of the longer name
    ("Thamizh Selvi Murugan", "Tamil"),         # same sound key counts as the same word
])
def test_shorter_name_inside_longer_is_check(a, b):
    m = compare_names(a, b)
    assert m.status == "check" and m.score >= CHECK_SCORE
    assert is_short_form(*(normalise_name(x).split() for x in (a, b)))


def test_short_form_reason_when_floor_applies():
    assert compare_names("Divya Bharathi", "Divya") == compare_names("Divya", "Divya Bharathi")
    assert compare_names("Divya Bharathi", "Divya").reason == "short_form"


@pytest.mark.parametrize("a, b", [
    ("Divya Bharathi Kannan", "S. Divya"),  # S matches no word of the longer name
    ("Divya Bharathi", "Priya"),            # the word itself is different
    ("Selvam Vignesh", "S"),                # an initial alone is not a name
])
def test_not_a_short_form(a, b):
    assert not is_short_form(*(normalise_name(x).split() for x in (a, b)))
    assert compare_names(a, b).status == "mismatch"
