"""Cross-document checks: name, date of birth and gender must agree on every document.

Input: the details the user confirmed on the page, one dict per document:
    {"doc_type": "aadhaar", "fields": {"name": "...", "dob": "2005-03-14", "gender": "male"}}

Output: a list of result items. An item has ONLY codes, document types and numbers, never a name
or date, so it is safe to log and (later) to send to Gemini:
    {"code": "name_mismatch", "status": "fail", "docs": ["aadhaar", "marksheet"], "idx": [0, 2],
     "fix_key": "fix_name", "score": 51, "reason": "different_names"}
`idx` points into the input list, so the page can show the real values next to the item locally.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations

from app.matching.tamil_name import compare_names

DOC_TYPES = ("aadhaar", "community", "income", "marksheet")
STATUS = {"match": "pass", "check": "warn", "mismatch": "fail"}


@dataclass
class Doc:
    doc_type: str
    index: int  # position in the input list
    label: str  # "marksheet", or "marksheet_2" for a second marksheet
    fields: dict = field(default_factory=dict)

    def value(self, name: str):
        """The field value, or None if empty. Strings are trimmed."""
        v = self.fields.get(name)
        if isinstance(v, str):
            v = v.strip()
        return v if v not in ("", None) else None


def make_docs(documents: list[dict]) -> list[Doc]:
    """Give each document a label; a repeated type gets _2, _3 ..."""
    seen: dict[str, int] = {}
    docs = []
    for i, d in enumerate(documents):
        t = d["doc_type"]
        seen[t] = seen.get(t, 0) + 1
        docs.append(Doc(t, i, t if seen[t] == 1 else f"{t}_{seen[t]}", dict(d.get("fields") or {})))
    return docs


def item(code: str, status: str, docs: list[Doc], fix_key: str | None = None, **extra) -> dict:
    return {"code": code, "status": status, "docs": [d.label for d in docs], "idx": [d.index for d in docs],
            "fix_key": fix_key, **extra}


def _first(docs: list[Doc], doc_type: str) -> Doc | None:
    return next((d for d in docs if d.doc_type == doc_type), None)


# ---------- name ----------

def check_names(docs: list[Doc]) -> list[dict]:
    """Compare every document's name with the Aadhaar name (the record portals check against).

    Without an Aadhaar (or with an empty Aadhaar name) the first document with a name is the reference.
    """
    out = []
    has_name_field = [d for d in docs if d.doc_type in DOC_TYPES]  # every type we read has a name field
    for d in has_name_field:
        if d.value("name") is None:
            out.append(item("name_empty", "warn", [d], "fill_field"))
    named = [d for d in has_name_field if d.value("name") is not None]
    if len(named) < 2:
        return out
    ref = next((d for d in named if d.doc_type == "aadhaar"), named[0])
    for other in named:
        if other is ref:
            continue
        m = compare_names(ref.value("name"), other.value("name"))
        status = STATUS[m.status]
        code = {"pass": "name_match", "warn": "name_check", "fail": "name_mismatch"}[status]
        fix = {"pass": None, "warn": "check_name", "fail": "fix_name"}[status]
        out.append(item(code, status, [ref, other], fix, score=m.score, reason=m.reason))
    return out


# ---------- date of birth ----------

def parse_dob(value) -> tuple[int, date | None] | None:
    """'2005-03-14' -> (2005, date); '2005' (year only, some Aadhaar cards) -> (2005, None); else None."""
    if value is None:
        return None
    text = str(value).strip()
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text):
        try:
            d = date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
        return d.year, d
    if re.fullmatch(r"(19|20)\d{2}", text):
        return int(text), None
    return None


def check_dob(docs: list[Doc]) -> list[dict]:
    """Aadhaar vs marksheet. A year-only Aadhaar can only be compared by year -> warn at best."""
    aadhaar, marks = _first(docs, "aadhaar"), _first(docs, "marksheet")
    if not aadhaar or not marks:
        return []  # nothing to compare; a missing document is reported by the validity check
    empty = [d for d in (aadhaar, marks) if parse_dob(d.value("dob")) is None]
    if empty:
        return [item("dob_empty", "warn", empty, "fill_field")]
    (ya, da), (ym, dm) = parse_dob(aadhaar.value("dob")), parse_dob(marks.value("dob"))
    pair = [aadhaar, marks]
    if da and dm:
        return [item("dob_match", "pass", pair) if da == dm else item("dob_mismatch", "fail", pair, "fix_dob")]
    if ya != ym:
        return [item("dob_mismatch", "fail", pair, "fix_dob")]
    return [item("dob_year_only", "warn", pair, "update_aadhaar_dob" if da is None else "fill_field")]


# ---------- gender ----------

def check_gender(docs: list[Doc]) -> list[dict]:
    """Every document that shows a gender must show the same one as the Aadhaar (or the first one)."""
    with_gender = [d for d in docs if d.value("gender") is not None]
    if len(with_gender) < 2:
        return []
    ref = next((d for d in with_gender if d.doc_type == "aadhaar"), with_gender[0])
    out = []
    for other in with_gender:
        if other is ref:
            continue
        same = str(ref.value("gender")).lower() == str(other.value("gender")).lower()
        out.append(item("gender_match", "pass", [ref, other]) if same
                   else item("gender_mismatch", "fail", [ref, other], "fix_gender"))
    return out


# ---------- agreement table (for the report's "odd one out" vote) ----------

def _dob_status(a: tuple, b: tuple) -> str:
    (ya, da), (yb, db) = a, b
    if da and db:
        return "pass" if da == db else "fail"
    return "warn" if ya == yb else "fail"  # a year-only DOB can only agree by year


def agreement(docs: list[Doc]) -> dict:
    """Every PAIR of documents that both show a name (or a date of birth), with pass / warn / fail only.

    check_names compares each document with the Aadhaar only; this table also says whether the other
    documents agree with EACH OTHER, so the report can find the one document that is different.
    Anonymous like every item: indexes, document labels and statuses, never a name or a date.
    """
    named = [d for d in docs if d.doc_type in DOC_TYPES and d.value("name") is not None]
    names = [{"idx": [a.index, b.index], "docs": [a.label, b.label],
              "status": STATUS[compare_names(a.value("name"), b.value("name")).status]}
             for a, b in combinations(named, 2)]
    dated = [(d, parse_dob(d.value("dob"))) for d in docs]
    dated = [(d, p) for d, p in dated if p is not None]
    dobs = [{"idx": [a.index, b.index], "docs": [a.label, b.label], "status": _dob_status(pa, pb)}
            for (a, pa), (b, pb) in combinations(dated, 2)]
    return {"name": names, "dob": dobs}
