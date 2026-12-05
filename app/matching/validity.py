"""Missing documents and certificate expiry, using the scheme rules in rules/*.yaml.

The YAML values must come from the official G.O. While a value is still a placeholder (null),
we SKIP that check and say so, instead of guessing.
"""
import calendar
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.matching.compare import DOC_TYPES, Doc, item

RULES_DIR = Path(__file__).resolve().parent.parent.parent / "rules"
HAS_ISSUE_DATE = ("community", "income")  # documents with a date of issue (see app/extract/fields.py)


@dataclass(frozen=True)
class SchemeRules:
    id: str
    name_en: str
    name_ta: str
    required_documents: tuple[str, ...]
    validity_months: dict = field(default_factory=dict)  # doc type -> months, or None (not confirmed)
    source: str | None = None


def _load_file(path: Path) -> SchemeRules:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    required = tuple(data.get("required_documents") or ())
    unknown = set(required) - set(DOC_TYPES)
    if unknown:
        raise ValueError(f"{path.name}: unknown document type(s) {sorted(unknown)}")
    return SchemeRules(id=data["id"], name_en=data.get("name_en", data["id"]), name_ta=data.get("name_ta", data["id"]),
                       required_documents=required, validity_months=dict(data.get("validity_months") or {}),
                       source=data.get("source"))


def load_rules(rules_dir: Path = RULES_DIR) -> dict[str, SchemeRules]:
    """All schemes in rules_dir, by id, in file-name order."""
    return {r.id: r for r in (_load_file(p) for p in sorted(rules_dir.glob("*.yaml")))}


@lru_cache
def default_rules() -> dict[str, SchemeRules]:
    """The project's rules/ folder, read once."""
    return load_rules()


def months_valid(rules: SchemeRules, doc_type: str) -> int | None:
    """Validity in months, or None if the rule is missing / not confirmed yet (then the check is skipped)."""
    v = rules.validity_months.get(doc_type)
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def add_months(d: date, months: int) -> date:
    """31 Jan + 1 month -> 28/29 Feb (the last day of the month, when the day doesn't exist)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def check_missing(docs: list[Doc], rules: SchemeRules) -> list[dict]:
    out = []
    for t in rules.required_documents:
        present = [d for d in docs if d.doc_type == t]
        out.append(item("doc_present", "pass", present[:1], doc_type=t) if present else
                   {**item("doc_missing", "fail", [], f"get_{t}"), "doc_type": t})
    return out


def check_expiry(docs: list[Doc], rules: SchemeRules, today: date | None = None) -> tuple[list[dict], list[dict]]:
    """Returns (items, skipped). `skipped` lists the checks we could not run because a rule is missing."""
    today = today or date.today()
    items, skipped = [], []
    for d in docs:
        if d.doc_type not in HAS_ISSUE_DATE:
            continue
        months = months_valid(rules, d.doc_type)
        if months is None:
            skipped.append(item("expiry_not_checked", "skip", [d]))
            continue
        issued = _iso_date(d.value("issue_date"))
        if issued is None:
            items.append(item("issue_date_empty", "warn", [d], "fill_field"))
        elif issued > today:
            items.append(item("issue_date_future", "warn", [d], "check_issue_date"))
        elif today > add_months(issued, months):
            items.append(item("cert_expired", "fail", [d], "renew_certificate"))
        else:
            items.append(item("cert_valid", "pass", [d]))
    return items, skipped


def _iso_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None
