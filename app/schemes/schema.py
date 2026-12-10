"""The strict format of one scheme file (rules/<id>.yaml), checked with Pydantic.

Any unknown key, profile field, category or document code is an error (extra="forbid" + fixed lists),
so a typo fails the tests instead of silently doing nothing. Values must come from official text:
every quote has a *.gov.in source_url, and a test checks the quote is really in the saved text.
"""
import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.eligibility.engine import CHECKS, NUMBER_CHECKS, SOURCE_TYPES, STATUSES, is_official_url
from app.schemes.profile_fields import DOC_CODES, FIELD_NAMES, NEVER_UPLOADED, PROFILE_FIELDS, READABLE_DOCS, \
    SCHOOL_LEVELS, STUDENT_LEVELS

# ---------- fixed lists ----------

CATEGORY_LEVELS = ("school", "college", "iti_diploma")
CATEGORY_GROUPS = ("girls", "bc_mbc_dnc", "sc_st", "minority", "differently_abled", "first_graduate", "merit", "all")
BENEFIT_TYPES = ("scholarship", "fee_waiver", "monthly_support", "exam_fee", "hostel")
# unconfirmed = no official page says how to apply (only a contact is given).
CHANNELS = ("school", "college_nodal", "online_portal", "unconfirmed")
# Every Tamil text says where it comes from: official = copied word for word from a saved official Tamil text
# (a test checks this); translated = we translated it (from English), so a person should review it.
TA_SOURCES = ("official", "translated")
# A label shown before a how-to-apply step. Only the code is in the YAML; the EN/TA words are in app/web/texts.py
# (key "step_label_<code>"), so an official quote can stay exactly as written.
STEP_LABELS = ("contact",)
# browse_only = show who it's for, the documents and how to apply, but no upload or check (users under 18: DPDP
# needs verifiable parental consent for them). browse_and_check = the full document check is offered too.
MODES = ("browse_only", "browse_and_check")
# Who wrote a part: "ai" = drafted by scripts/draft_scheme.py (Gemini), then reviewed by a person.
DRAFTED_BY = ("ai",)

FieldName = Literal[FIELD_NAMES]
StudentLevel = Literal[STUDENT_LEVELS]
DocCode = Literal[DOC_CODES]
TaSource = Literal[TA_SOURCES]
TaSources = TaSource | list[TaSource]  # one value, or one per sentence / step when they differ


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _check_ta_sources(name: str, ta, sources) -> None:
    """A list of ta_source values needs exactly one value per Tamil sentence / step."""
    if isinstance(sources, list) and len(sources) != (len(ta) if isinstance(ta, list) else 1):
        raise ValueError(f"{name}_source: give one value, or one per item of {name}")


def _official(url: str) -> str:
    if not is_official_url(url):
        raise ValueError(f"{url!r} is not an official *.gov.in site")
    return url


Text = Annotated[str, StringConstraints(pattern=r"\S")]  # not empty, not only spaces
OfficialUrl = Annotated[str, AfterValidator(_official)]


# ---------- parts ----------

class Citation(Strict):
    """Where a piece of text comes from: copied word for word from the saved official page."""
    source_url: OfficialUrl
    source_quote: Text
    source_type: Literal[SOURCE_TYPES]


class Condition(Strict):
    """One eligibility rule. Same keys as before; `field`/`when`/`unless` use the fixed profile fields."""
    code: Text
    field: FieldName | None
    check: Literal[CHECKS]
    value: Any
    when: dict[FieldName, list] | None = None
    unless: dict[FieldName, list] | None = None
    source_url: OfficialUrl
    source_quote: Text
    source_type: Literal[SOURCE_TYPES]
    verified_on: dt.date
    status: Literal[STATUSES]
    also_in: Citation | None = None
    conflict: str | None = None
    depends_en: str | None = None
    depends_ta: str | None = None
    depends_ta_source: TaSource | None = None
    drafted_by: Literal[DRAFTED_BY] | None = None

    @model_validator(mode="after")
    def _values_are_known(self):
        if (self.depends_ta is None) != (self.depends_ta_source is None):
            raise ValueError(f"{self.code}: depends_ta needs depends_ta_source (official | translated)")
        if self.field is None and self.check != "not_asked":
            raise ValueError(f"{self.code}: only a not_asked rule may have no field")
        for key in ("when", "unless"):
            for name, values in (getattr(self, key) or {}).items():
                allowed = PROFILE_FIELDS[name].values
                bad = [v for v in values if v is not None and allowed is not None and v not in allowed]
                if bad:
                    raise ValueError(f"{self.code}: {key}.{name} has unknown value(s) {bad}")
        if self.field and self.check == "one_of" and self.value is not None:
            allowed = PROFILE_FIELDS[self.field].values
            bad = [v for v in self.value if allowed is not None and v not in allowed]
            if bad:
                raise ValueError(f"{self.code}: {self.field} has unknown value(s) {bad}")
        if self.field and self.check in NUMBER_CHECKS and PROFILE_FIELDS[self.field].values is not None:
            raise ValueError(f"{self.code}: a max check needs a number field, not {self.field}")
        return self


class Version(Strict):
    """A group of student levels sharing the same conditions (e.g. school = class_11_12)."""
    id: Text
    label_en: Text
    label_ta: Text
    label_ta_source: TaSource
    student_levels: list[StudentLevel] = Field(min_length=1)
    conditions: list[Condition]


class Categories(Strict):
    level: list[Literal[CATEGORY_LEVELS]] = Field(min_length=1)
    group: list[Literal[CATEGORY_GROUPS]] = Field(min_length=1)
    benefit_type: list[Literal[BENEFIT_TYPES]] = Field(min_length=1)


class DocumentNeed(Strict):
    """checkable = our app reads it; reminder_only = we only remind the user (never uploaded)."""
    doc: DocCode
    use: Literal["checkable", "reminder_only"]
    validity_months: int | None = None  # null = no official number: the expiry check is skipped

    @model_validator(mode="after")
    def _use_is_allowed(self):
        if self.doc in NEVER_UPLOADED and self.use != "reminder_only":
            raise ValueError(f"{self.doc} can only be reminder_only (bank details are never uploaded)")
        if self.use == "checkable" and self.doc not in READABLE_DOCS:
            raise ValueError(f"{self.doc} can't be checkable: the app can only read {READABLE_DOCS}")
        if self.validity_months is not None and self.use != "checkable":
            raise ValueError(f"{self.doc}: validity_months only makes sense for a checkable document")
        return self


class HowToApply(Strict):
    channel: Literal[CHANNELS]
    portal_url: OfficialUrl | None = None  # only an official *.gov.in portal; null if the official one isn't known
    steps_en: list[Text] = Field(min_length=1)
    steps_ta: list[Text] = Field(min_length=1)
    steps_ta_source: TaSources
    step_labels: list[Literal[STEP_LABELS] | None] | None = None  # one per step (null = no label)
    sources: list[Citation] = Field(min_length=1)

    @model_validator(mode="after")
    def _same_steps(self):
        if len(self.steps_en) != len(self.steps_ta):
            raise ValueError("steps_en and steps_ta must have the same number of steps (English + Tamil)")
        _check_ta_sources("steps_ta", self.steps_ta, self.steps_ta_source)
        if self.step_labels is not None and len(self.step_labels) != len(self.steps_en):
            raise ValueError("step_labels needs one entry per step (null = no label)")
        return self


class Deadline(Strict):
    """Only an official last date, never a guess."""
    date: dt.date
    source_url: OfficialUrl
    source_quote: Text


class LatestUpdate(Strict):
    """A newer official document shown next to the main page (e.g. the latest policy note), with its date."""
    source_url: OfficialUrl
    title_en: Text
    title_ta: Text
    title_ta_source: TaSource
    as_of: Text  # the date or period printed on the document, e.g. "2026-27" (never a guess)


class Note(Citation):
    """An official remark that is NOT a rule (the engine never reads it), e.g. an order about the order of
    payments. Always needs_confirmation: shown as "to confirm", never used to decide eligibility."""
    text_en: Text
    text_ta: Text
    text_ta_source: TaSource
    status: Literal["needs_confirmation"]


# ---------- one scheme ----------

class Scheme(Strict):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    name_en: Text
    name_ta: Text
    name_ta_source: TaSource
    department_en: Text
    department_ta: Text
    department_ta_source: TaSource
    level: Literal["school", "college", "both"]
    status: Literal["active", "paused"]
    mode: Literal[MODES]
    # draft: true = written by the drafting tool and not reviewed yet. The catalog refuses to load it.
    draft: bool = False
    drafted_by: Literal[DRAFTED_BY] | None = None
    categories: Categories
    who: list[Version] = Field(min_length=1)
    # One text, or a list of sentences (same order in English and Tamil) when their ta_source differs.
    benefits_en: Text | list[Text]
    benefits_ta: Text | list[Text]
    benefits_ta_source: TaSources
    benefits_sources: list[Citation] = Field(min_length=1)
    documents_required: list[DocumentNeed] = Field(min_length=1)
    # verified = the official page lists these documents; needs_confirmation = our best list, not official yet
    documents_status: Literal[STATUSES]
    documents_sources: list[Citation] = Field(default_factory=list)
    # A short line shown under the documents, e.g. when no official list exists (our own words: no quote).
    documents_note_en: Text | None = None
    documents_note_ta: Text | None = None
    documents_note_ta_source: TaSource | None = None
    how_to_apply: HowToApply
    deadline: Deadline | None = None
    sources: list[OfficialUrl] = Field(min_length=1)  # the first one is the main page (shown as the official link)
    latest_update: LatestUpdate | None = None
    notes: list[Note] = Field(default_factory=list)  # official remarks that are not rules (never verified)
    catalog_verified_on: dt.date

    @model_validator(mode="after")
    def _consistent(self):
        if isinstance(self.benefits_en, list) != isinstance(self.benefits_ta, list) or (
                isinstance(self.benefits_en, list) and len(self.benefits_en) != len(self.benefits_ta)):
            raise ValueError("benefits_en and benefits_ta must have the same shape (one text, or the same number of sentences)")
        _check_ta_sources("benefits_ta", self.benefits_ta, self.benefits_ta_source)
        levels = [lvl for v in self.who for lvl in v.student_levels]
        if len(levels) != len(set(levels)):
            raise ValueError("who: each student level may be in only one version")
        docs = [d.doc for d in self.documents_required]
        if len(docs) != len(set(docs)):
            raise ValueError("documents_required: a document is listed twice")
        if self.documents_status == "verified" and not self.documents_sources:
            raise ValueError("documents_status verified needs documents_sources (the official list)")
        school = "school" in self.categories.level
        college = bool({"college", "iti_diploma"} & set(self.categories.level))
        if (school, college) != (self.level in ("school", "both"), self.level in ("college", "both")):
            raise ValueError(f"level {self.level!r} doesn't match categories.level {self.categories.level}")
        if not (self.documents_note_en is None) == (self.documents_note_ta is None) == (self.documents_note_ta_source is None):
            raise ValueError("documents_note needs documents_note_en, documents_note_ta and documents_note_ta_source together")
        if self.latest_update is not None and self.latest_update.source_url not in self.sources:
            raise ValueError("latest_update.source_url must be one of the scheme's sources")
        if self.mode == "browse_and_check" and set(levels) <= set(SCHOOL_LEVELS):
            raise ValueError("mode: a scheme only for school students (under 18) must be browse_only "
                             "(DPDP: under-18 data needs verifiable parental consent)")
        if self.mode == "browse_only" and any(d.use == "checkable" for d in self.documents_required):
            raise ValueError("mode: a browse_only scheme has no document check, so every document is reminder_only")
        return self
