"""Scheme catalog v2: every scheme is one YAML file in rules/, checked against app/schemes/schema.py.

Adding a scheme = adding a YAML file (see docs/ADDING_A_SCHEME.md), no code.
Drafts (rules/drafts/, written by scripts/draft_scheme.py) are never loaded: only rules/*.yaml is read, and a
file still marked `draft: true` is refused even if someone copies it into rules/.

Loading checks, in order: valid YAML -> the Pydantic schema (unknown keys, fields, categories, doc codes,
non-official URLs) -> file name == id -> the eligibility engine's own safety rules (OCR numbers, EN + TA
pairs, verified values). Any problem raises CatalogError naming the file and the field.

The eligibility engine and the document check still use their older shapes; `to_engine` and `to_rules`
convert a Scheme into those, so their behaviour is unchanged.
"""
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import ValidationError

from app.eligibility.engine import RULES_DIR, validate_scheme
from app.matching.validity import HAS_ISSUE_DATE, SchemeRules
from app.schemes.schema import BENEFIT_TYPES, CATEGORY_GROUPS, CATEGORY_LEVELS, Condition, Scheme

# The engine and POST /api/report still use these older answer names for two profile fields.
ENGINE_NAMES = {"student_level": "course_level", "annual_family_income": "annual_income"}


class CatalogError(ValueError):
    """A scheme file is invalid. The message names the file and the field."""


def _where(loc: tuple) -> str:
    return ".".join(str(p) for p in loc) or "(top level)"


def load_file(path: Path) -> Scheme:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise CatalogError(f"{path.name}: not valid YAML: {e}") from None
    if not isinstance(data, dict):
        raise CatalogError(f"{path.name}: expected a scheme (key: value pairs), got {type(data).__name__}")
    try:
        scheme = Scheme.model_validate(data)
    except ValidationError as e:
        lines = [f"  {_where(err['loc'])}: {err['msg']}" for err in e.errors()]
        raise CatalogError(f"{path.name}: {len(lines)} problem(s)\n" + "\n".join(lines)) from None
    if scheme.draft:
        raise CatalogError(f"{path.name}: still a draft (draft: true). Review it, then remove the draft flag")
    if scheme.id != path.stem:
        raise CatalogError(f"{path.name}: id {scheme.id!r} must match the file name ({path.stem!r})")
    try:
        validate_scheme(to_engine(scheme), path.name)
    except ValueError as e:
        raise CatalogError(f"{path.name}: {e}") from None
    return scheme


def load_catalog(rules_dir: Path = RULES_DIR) -> dict[str, Scheme]:
    """All schemes in rules_dir, by id, in file-name order."""
    return {s.id: s for s in (load_file(p) for p in sorted(rules_dir.glob("*.yaml")))}


@lru_cache
def default_catalog() -> dict[str, Scheme]:
    """The project's rules/ folder, read once (and checked at app start-up)."""
    return load_catalog()


# ---------- helpers ----------

def all_schemes() -> list[Scheme]:
    return list(default_catalog().values())


def get_scheme(scheme_id: str) -> Scheme | None:
    return default_catalog().get(scheme_id)


def can_check(scheme_id: str) -> bool:
    """Is the document check offered? browse_only schemes (e.g. school students under 18) only show information."""
    scheme = get_scheme(scheme_id)
    return scheme is not None and scheme.mode == "browse_and_check"


def schemes_by_category(level: str | None = None, group: str | None = None, benefit_type: str | None = None,
                        include_paused: bool = False) -> list[Scheme]:
    """Schemes in every given category (None = any). A misspelt category is an error, not an empty list."""
    for value, allowed, name in ((level, CATEGORY_LEVELS, "level"), (group, CATEGORY_GROUPS, "group"),
                                 (benefit_type, BENEFIT_TYPES, "benefit_type")):
        if value is not None and value not in allowed:
            raise ValueError(f"unknown {name} {value!r}; use one of {allowed}")
    return [s for s in all_schemes()
            if (include_paused or s.status == "active")
            and (level is None or level in s.categories.level)
            and (group is None or group in s.categories.group)
            and (benefit_type is None or benefit_type in s.categories.benefit_type)]


def how_to_apply_steps(scheme: Scheme, lang: str) -> list[dict]:
    """[{label, text}] in one language, for the page and print. label = e.g. "For help, contact:" or None."""
    from app.web.texts import get_texts  # plain data module
    t = get_texts(lang)
    h = scheme.how_to_apply
    steps = h.steps_ta if t["html_lang"] == "ta" else h.steps_en
    labels = h.step_labels or [None] * len(steps)
    return [{"label": t[f"step_label_{code}"] if code else None, "text": text} for code, text in zip(labels, steps)]


# ---------- the older shapes ----------

def _engine_name(field: str) -> str:
    return ENGINE_NAMES.get(field, field)


def _engine_condition(cond: Condition) -> dict:
    d = cond.model_dump(exclude_unset=True, exclude={"depends_ta_source"})  # only the YAML keys, like before
    if d.get("field") is not None:
        d["field"] = _engine_name(d["field"])
    for key in ("when", "unless"):
        if d.get(key) is not None:
            d[key] = {_engine_name(k): v for k, v in d[key].items()}
    return d


def checkable_documents(scheme: Scheme) -> tuple[str, ...]:
    return tuple(d.doc for d in scheme.documents_required if d.use == "checkable")


def to_engine(scheme: Scheme) -> dict:
    """The dict the eligibility engine reads (`versions` with `course_levels` and old field names)."""
    out = {"id": scheme.id, "name_en": scheme.name_en, "name_ta": scheme.name_ta, "source": scheme.sources[0],
           "required_documents": list(checkable_documents(scheme)),
           "versions": [{"id": v.id, "label_en": v.label_en, "label_ta": v.label_ta,
                         "course_levels": list(v.student_levels),
                         "conditions": [_engine_condition(c) for c in v.conditions]} for v in scheme.who]}
    if scheme.deadline is not None:
        out["deadline"] = scheme.deadline.model_dump()
    return out


def to_rules(scheme: Scheme) -> SchemeRules:
    """What the document check reads: the checkable documents and their validity (null = not confirmed)."""
    return SchemeRules(id=scheme.id, name_en=scheme.name_en, name_ta=scheme.name_ta,
                       required_documents=checkable_documents(scheme),
                       validity_months={d.doc: d.validity_months for d in scheme.documents_required
                                        if d.use == "checkable" and d.doc in HAS_ISSUE_DATE},
                       source=scheme.sources[0])
