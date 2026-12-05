"""Compare two person names the way a Tamil Nadu office clerk would.

Steps:
1. Normalise: Tamil script -> Latin letters, upper case, dots and commas become spaces, extra spaces go.
   "எஸ். விக்னேஷ்" -> "S VIGNESH", "VIGNESH.S" -> "VIGNESH S".
2. Split into words and initials (a single letter). An initial can sit before or after the name.
3. Pair the words of the two names and score each pair with RapidFuzz on a "sound key"
   (Vignesh / விக்னேஷ் / Vigneswaran-style spellings: TH=T, SH=S, G=K, D=T, double letters = one ...).
   A left-over initial may stand for a full word that starts with the same letter ("S" ~ "Selvam").
4. Score 0-100: >= 90 match, 75-89 check (warn), < 75 mismatch. A short reason code says why.
5. Two safety floors turn a "mismatch" into "check" (score raised to 75), because we can't be sure:
   - the names are in different scripts (Tamil vs English letters): reason "cross_script";
   - every word of the shorter name is in the longer one ("Divya" / "Divya Bharathi"): reason "short_form".

The result holds only a number and codes, never the names, so it is safe to log or send to an LLM.
"""
import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

MATCH_SCORE = 90  # >= this: same name
CHECK_SCORE = 75  # >= this (and < MATCH_SCORE): probably the same, the user should check

SHORT_FORM_SCORE = 80   # "Vignesh" vs "Vigneshwaran": one is the start of the other -> check
INITIAL_WORD_SCORE = 95  # initial "S" standing for the word "Selvam"
INITIAL_WEIGHT = 1       # an initial counts like one letter of a word
MISSING_INITIAL_WEIGHT = 1
MISSING_WORD_SHARE = 0.25  # an extra word on one side costs a quarter of its length
MIN_SHORT_FORM_LEN = 4  # "Ram" vs "Ramesh" is not treated as a short form

# ---------- Tamil -> Latin (a small table made for names; Tamil script has no G/D/B letters) ----------

_TAMIL_VOWELS = {  # independent vowels
    0x0B85: "A", 0x0B86: "A", 0x0B87: "I", 0x0B88: "I", 0x0B89: "U", 0x0B8A: "U",  # அ ஆ இ ஈ உ ஊ
    0x0B8E: "E", 0x0B8F: "E", 0x0B90: "AI", 0x0B92: "O", 0x0B93: "O", 0x0B94: "AU",  # எ ஏ ஐ ஒ ஓ ஔ
    0x0B83: "H",  # ஃ (aytham)
}
_TAMIL_CONSONANTS = {
    0x0B95: "K", 0x0B99: "NG", 0x0B9A: "S", 0x0B9C: "J", 0x0B9E: "NJ", 0x0B9F: "T",  # க ங ச ஜ ஞ ட
    0x0BA3: "N", 0x0BA4: "TH", 0x0BA8: "N", 0x0BA9: "N", 0x0BAA: "P", 0x0BAE: "M",  # ண த ந ன ப ம
    0x0BAF: "Y", 0x0BB0: "R", 0x0BB1: "R", 0x0BB2: "L", 0x0BB3: "L", 0x0BB4: "ZH",  # ய ர ற ல ள ழ
    0x0BB5: "V", 0x0BB6: "SH", 0x0BB7: "SH", 0x0BB8: "S", 0x0BB9: "H",  # வ ஶ ஷ ஸ ஹ
}
_TAMIL_SIGNS = {  # vowel signs written after a consonant
    0x0BBE: "A", 0x0BBF: "I", 0x0BC0: "I", 0x0BC1: "U", 0x0BC2: "U", 0x0BC6: "E",  # ா ி ீ ு ூ ெ
    0x0BC7: "E", 0x0BC8: "AI", 0x0BCA: "O", 0x0BCB: "O", 0x0BCC: "AU", 0x0BD7: "",  # ே ை ொ ோ ௌ
}
PULLI = 0x0BCD  # ் : the consonant has no vowel
TAMIL_RE = re.compile(f"[{chr(0x0B80)}-{chr(0x0BFF)}]")
ZERO_WIDTH = {0x200C: None, 0x200D: None}

# English letters spelled in Tamil, used as initials: "எஸ். விக்னேஷ்" = "S. Vignesh".
_TAMIL_LETTER_NAMES = {
    "ஏ": "A", "பி": "B", "சி": "C", "டி": "D", "எஃப்": "F", "ஜி": "G", "எச்": "H", "ஐ": "I",
    "ஜே": "J", "கே": "K", "எல்": "L", "எம்": "M", "என்": "N", "ஓ": "O", "கியூ": "Q", "ஆர்": "R",
    "எஸ்": "S", "யூ": "U", "வி": "V", "டபிள்யூ": "W", "எக்ஸ்": "X", "ஒய்": "Y", "இசட்": "Z",
}

# Titles that are not part of the name. Only removed when they come first.
_TITLES = {"MR", "MRS", "MS", "MISS", "SMT", "TMT", "SHRI", "THIRU", "THIRUMATHI", "DR",
           "திரு", "திருமதி"}
_TITLES_WITH_DOT = {"SELVI", "SRI", "KUMARI", "செல்வி", "குமாரி"}  # also real names: only "Selvi." is a title


def transliterate_tamil(word: str) -> str:
    """'விக்னேஷ்' -> 'VIKNESH'. Non-Tamil characters are kept as they are."""
    out = []
    for ch in word:
        cp = ord(ch)
        if cp in _TAMIL_CONSONANTS:
            out.append(_TAMIL_CONSONANTS[cp] + "A")  # inherent "a"; a sign or pulli below replaces it
        elif cp in _TAMIL_SIGNS or cp == PULLI:
            if out and out[-1].endswith("A"):
                out[-1] = out[-1][:-1]
            out.append(_TAMIL_SIGNS.get(cp, ""))
        elif cp in _TAMIL_VOWELS:
            out.append(_TAMIL_VOWELS[cp])
        else:
            out.append(ch)
    return "".join(out)


def _tamil_syllables(word: str) -> int:
    """Letters that carry a vowel: 'செ' -> 1, 'ரவி' -> 2 (a consonant with pulli doesn't count)."""
    cps = [ord(c) for c in word]
    return sum(1 for i, cp in enumerate(cps)
               if (cp in _TAMIL_CONSONANTS or cp in _TAMIL_VOWELS) and (i + 1 >= len(cps) or cps[i + 1] != PULLI))


def _token(raw: str, has_dot: bool) -> str:
    """One piece of the name -> upper-case Latin letters ('' if nothing is left)."""
    if TAMIL_RE.search(raw):
        if raw in _TAMIL_LETTER_NAMES:
            return _TAMIL_LETTER_NAMES[raw]
        latin = transliterate_tamil(raw)
        if has_dot and _tamil_syllables(raw) == 1:  # "செ." is the initial S (from Selvam)
            return latin[:1]
        return re.sub(r"[^A-Z]", "", latin)
    return re.sub(r"[^A-Z]", "", raw.upper())


def name_tokens(name: str | None) -> list[str]:
    """'Selvi. S. Vignesh' -> ['S', 'VIGNESH'];  'VIGNESH.S' -> ['VIGNESH', 'S']."""
    if not name:
        return []
    text = unicodedata.normalize("NFC", name).translate(ZERO_WIDTH)
    pieces = re.findall(r"[^\s.,]+\.?", text)  # split on spaces, dots, commas; remember a dot after a piece
    tokens = []
    for i, piece in enumerate(pieces):
        raw, has_dot = piece.rstrip("."), piece.endswith(".")
        is_title = raw.upper() in _TITLES or (has_dot and raw.upper() in _TITLES_WITH_DOT)
        if i == 0 and is_title and len(pieces) > 1:
            continue
        if tok := _token(raw, has_dot):
            tokens.append(tok)
    return tokens


def normalise_name(name: str | None) -> str:
    """Upper case, no dots/commas, single spaces, Tamil script in Latin letters."""
    return " ".join(name_tokens(name))


# ---------- sound key: spellings that sound the same get the same key ----------

_FOLD = [("TH", "T"), ("DH", "D"), ("SH", "S"), ("CH", "S"), ("ZH", "L"), ("KH", "K"), ("GH", "G"),
         ("BH", "B"), ("PH", "F"), ("OW", "AU"), ("EE", "I"), ("OO", "U"), ("W", "V"), ("G", "K"), ("D", "T"),
         ("B", "P"), ("Z", "S"), ("Q", "K"), ("X", "KS")]


def sound_key(token: str) -> str:
    """'VIGNESH' and 'VIKNESH' (from Tamil) -> 'VIKNES'; 'MOHAMMED' and 'MOHAMED' -> 'MOHAMET'.

    OW/AU: Gowtham = Gautham. Note: 'W' becomes 'V' only after this step."""
    for a, b in _FOLD:
        token = token.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", token)  # double letters -> one


def _initial_key(letter: str) -> str:
    # C and S are both written ச in Tamil; the other pairs come from the sound key.
    return "S" if letter == "C" else sound_key(letter)


# ---------- comparing ----------

@dataclass(frozen=True)
class NameMatch:
    score: int   # 0-100
    status: str  # "match" | "check" | "mismatch"
    reason: str  # short code, see REASONS


REASONS = (
    "exact",                  # same letters after normalising
    "same_after_normalising", # only order, dots, commas, case or a title differ
    "tamil_script",           # same after reading Tamil script as Latin
    "spelling_variant",       # sounds the same / one letter off ("Mohamed" / "Mohammed")
    "initial_matches_word",   # "S" stands for "Selvam"
    "short_form",             # "Vignesh" / "Vigneshwaran", or "Divya" inside "Divya Bharathi"
    "missing_initial",        # one name has an extra initial
    "initial_differs",        # "S Vignesh" / "R Vignesh"
    "missing_word",           # one name has an extra word
    "cross_script",           # one name in Tamil, one in English letters: never worse than check
    "different_names",        # the words don't look alike
    "name_missing",           # one of the names is empty
)
# When several things happened, report the most important one (first in this list).
_PRIORITY = ["different_names", "initial_differs", "missing_word", "missing_initial", "short_form",
             "initial_matches_word", "tamil_script", "spelling_variant"]


def status_for(score: float) -> str:
    return "match" if score >= MATCH_SCORE else "check" if score >= CHECK_SCORE else "mismatch"


def _merge_joined(words: list[str], other: list[str]) -> list[str]:
    """'SENTHIL KUMAR' vs 'SENTHILKUMAR': join two neighbouring words if the other name has them as one."""
    other_keys = {sound_key(w) for w in other}
    out, i = [], 0
    while i < len(words):
        if i + 1 < len(words) and sound_key(words[i] + words[i + 1]) in other_keys:
            out.append(words[i] + words[i + 1])
            i += 2
        else:
            out.append(words[i])
            i += 1
    return out


def _word_score(a: str, b: str) -> tuple[float, str | None]:
    ka, kb = sound_key(a), sound_key(b)
    score = fuzz.ratio(ka, kb)
    if score == 100:
        return 100.0, None if a == b else "spelling_variant"
    short, long_ = sorted((ka, kb), key=len)
    if len(short) >= MIN_SHORT_FORM_LEN and long_.startswith(short):
        return float(max(score, SHORT_FORM_SCORE)), "short_form"
    return score, "spelling_variant" if score >= CHECK_SCORE else "different_names"


def _script(name: str) -> str | None:
    if TAMIL_RE.search(name):
        return "tamil"
    return "latin" if re.search(r"[A-Za-z]", name) else None


def is_cross_script(a: str | None, b: str | None) -> bool:
    """One name written in Tamil script, the other in English letters."""
    return {_script(a or ""), _script(b or "")} == {"tamil", "latin"}


def _contained(short: list[str], long_: list[str]) -> bool:
    """Every token of `short` appears in `long_` (each used once). Words must have the same sound key;
    an initial may match an initial or a word with the same first letter. `short` needs one real word."""
    if not any(len(t) > 1 for t in short):
        return False
    pool = list(long_)
    for t in sorted(short, key=len, reverse=True):  # words first, so an initial can't take a word's place
        if len(t) > 1:
            hit = next((p for p in pool if len(p) > 1 and sound_key(p) == sound_key(t)), None)
        else:
            hit = next((p for p in pool if _initial_key(t) == (_initial_key(p) if len(p) == 1
                                                               else sound_key(p)[:1])), None)
        if hit is None:
            return False
        pool.remove(hit)
    return True


def is_short_form(ta: list[str], tb: list[str]) -> bool:
    """'Divya' and 'Divya Bharathi': the shorter name (fewer tokens) sits inside the longer one."""
    if len(ta) == len(tb):
        return False
    short, long_ = (ta, tb) if len(ta) < len(tb) else (tb, ta)
    return _contained(short, long_)


def compare_names(a: str | None, b: str | None) -> NameMatch:
    """Score two names 0-100 and say match / check / mismatch, with a reason code."""
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return NameMatch(0, "mismatch", "name_missing")
    if ta == tb:
        has_tamil = bool(TAMIL_RE.search(a or "") or TAMIL_RE.search(b or ""))
        same_text = re.sub(r"\s+", " ", (a or "").strip().upper()) == re.sub(r"\s+", " ", (b or "").strip().upper())
        return NameMatch(100, "match", "tamil_script" if has_tamil else "exact" if same_text else
                         "same_after_normalising")
    if sorted(ta) == sorted(tb):
        return NameMatch(100, "match", "same_after_normalising")

    words_a = [t for t in ta if len(t) > 1]
    words_b = [t for t in tb if len(t) > 1]
    inits_a = [t for t in ta if len(t) == 1]
    inits_b = [t for t in tb if len(t) == 1]
    words_a, words_b = _merge_joined(words_a, words_b), _merge_joined(words_b, words_a)

    parts: list[tuple[float, float]] = []  # (score, weight)
    notes: set[str] = set()

    # 1. Pair words, best pairs first.
    pairs = sorted(((*_word_score(x, y), i, j) for i, x in enumerate(words_a) for j, y in enumerate(words_b)),
                   key=lambda p: -p[0])
    used_a, used_b = set(), set()
    for score, note, i, j in pairs:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        parts.append((score, max(len(words_a[i]), len(words_b[j]))))
        if note:
            notes.add(note)
    left_words_a = [w for i, w in enumerate(words_a) if i not in used_a]
    left_words_b = [w for j, w in enumerate(words_b) if j not in used_b]

    # 2. Pair initials with the same letter.
    left_inits_a, left_inits_b = list(inits_a), list(inits_b)
    for x in list(left_inits_a):
        match = next((y for y in left_inits_b if _initial_key(y) == _initial_key(x)), None)
        if match is not None:
            left_inits_a.remove(x)
            left_inits_b.remove(match)
            parts.append((100.0, INITIAL_WEIGHT))

    # 3. A left-over initial may stand for a left-over word on the other side ("S" ~ "Selvam").
    for inits, words in ((left_inits_a, left_words_b), (left_inits_b, left_words_a)):
        for x in list(inits):
            word = next((w for w in words if _initial_key(x) == sound_key(w)[:1]), None)
            if word is not None:
                inits.remove(x)
                words.remove(word)
                parts.append((INITIAL_WORD_SCORE, len(word)))
                notes.add("initial_matches_word")

    # 4. Different initials facing each other (or an initial facing a word with another letter).
    for inits, other_inits, other_words in ((left_inits_a, left_inits_b, left_words_b),
                                            (left_inits_b, left_inits_a, left_words_a)):
        while inits and (other_inits or other_words):
            inits.pop()
            (other_inits or other_words).pop()
            parts.append((0.0, INITIAL_WEIGHT))
            notes.add("initial_differs")

    # 5. Whatever is left exists on one side only.
    for _ in left_inits_a + left_inits_b:
        parts.append((0.0, MISSING_INITIAL_WEIGHT))
        notes.add("missing_initial")
    for w in left_words_a + left_words_b:
        parts.append((0.0, len(w) * MISSING_WORD_SHARE))
        notes.add("missing_word")

    total = sum(w for _, w in parts)
    score = round(sum(s * w for s, w in parts) / total) if total else 0
    status = status_for(score)
    if status == "mismatch" and "missing_word" not in notes and "initial_differs" not in notes:
        reason = "different_names"
    else:
        if TAMIL_RE.search((a or "") + (b or "")):
            notes.add("tamil_script")
        reason = next((r for r in _PRIORITY if r in notes), "same_after_normalising")

    # Safety floors: in these cases the worst answer is "check", never "mismatch".
    if status == "mismatch":
        if is_short_form(ta, tb):
            return NameMatch(CHECK_SCORE, "check", "short_form")
        if is_cross_script(a, b):
            return NameMatch(CHECK_SCORE, "check", "cross_script")
    return NameMatch(score, status, reason)
