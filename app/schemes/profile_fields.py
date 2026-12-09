"""The fixed set of student details ("profile fields") that scheme rules may use, and where each one comes from.

This is the ONLY place that says which document can supply a field. Scheme YAML files never repeat it.
A later milestone uses `from_document` to ask the user only the questions no document can answer.

  from_document = a document code we can read (see READABLE_DOCS), or "ask_user"
  values        = the allowed answers, or None for a whole number (rupees)
"""
from dataclasses import dataclass

ASK_USER = "ask_user"

STUDENT_LEVELS = ("class_1_5", "class_6_8", "class_9_10", "class_11_12", "iti", "diploma", "ug", "pg")

# Document codes a scheme may list in documents_required.
DOC_CODES = ("aadhaar", "community", "income", "marksheet", "school_tc", "bank_passbook", "bonafide",
             "first_graduate_certificate", "disability_certificate", "nativity", "photo")
# The documents our app can read (Phase 2 extraction). Only these may be "checkable".
READABLE_DOCS = ("aadhaar", "community", "income", "marksheet")
# Never uploaded: bank details are sensitive and we can't check them, so we only remind.
NEVER_UPLOADED = ("bank_passbook",)


@dataclass(frozen=True)
class ProfileField:
    values: tuple | None  # None = a whole number
    from_document: str    # a READABLE_DOCS code, or ASK_USER


PROFILE_FIELDS: dict[str, ProfileField] = {
    # The marksheet shows the class / course passed; the current level is worked out from it (later milestone).
    "student_level": ProfileField(STUDENT_LEVELS, "marksheet"),
    "gender": ProfileField(("female", "male", "transgender"), "aadhaar"),
    "community": ProfileField(("BC", "MBC", "DNC", "SC", "ST", "OC", "minority"), "community"),
    "annual_family_income": ProfileField(None, "income"),
    "school_type": ProfileField(("govt", "aided", "private"), ASK_USER),
    "govt_school_6_12": ProfileField(("government", "rte_then_government", "aided", "no"), ASK_USER),
    "college_type": ProfileField(("government", "aided", "self_financing"), ASK_USER),
    "seat_quota": ProfileField(("government", "management"), ASK_USER),
    "ug_course": ProfileField(("degree_3yr", "professional_4yr"), ASK_USER),
    "first_graduate": ProfileField(("yes", "no"), ASK_USER),
    "disability": ProfileField(("yes", "no"), ASK_USER),
}

FIELD_NAMES = tuple(PROFILE_FIELDS)


def fields_from(doc: str) -> list[str]:
    """Profile fields this document can fill, e.g. fields_from("aadhaar") -> ["gender"]."""
    return [name for name, f in PROFILE_FIELDS.items() if f.from_document == doc]


def ask_user_fields() -> list[str]:
    """Profile fields no document can supply: the page has to ask these."""
    return fields_from(ASK_USER)
