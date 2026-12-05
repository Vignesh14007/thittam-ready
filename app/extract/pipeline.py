"""One image in -> masked image + document type + fields out. Everything stays in memory.

Rule: OCR runs ONCE per image. mask_image() does that run; its text lines (Aadhaar numbers
already replaced by XXXX) are reused here for doc-type detection and field extraction, then dropped.
"""
from dataclasses import dataclass, field

from app.extract.doctype import detect_doc_type
from app.extract.fields import extract_fields, overall_confidence
from app.privacy.aadhaar_mask import MaskResult, mask_image, mentions_aadhaar


@dataclass
class DocResult:
    mask: MaskResult  # masked image (None if needs_review) + counts
    doc_type: str  # aadhaar | community | income | marksheet | unknown
    fields: dict = field(default_factory=dict)  # {name: {value, confidence, source}}
    mentions_aadhaar: bool = False  # any Aadhaar word on the page: never send it to a cloud service

    @property
    def confidence(self) -> float:
        return overall_confidence(self.fields)


def read_document(image_bytes: bytes) -> DocResult:
    """Mask, detect the type and extract fields. Raises ValueError if the bytes are not an image."""
    return read_masked(mask_image(image_bytes))  # mask_image = the only OCR run for this image


def read_masked(mask: MaskResult) -> DocResult:
    """Second half of read_document: doc type + fields from the OCR text mask_image already read.

    Split out so the agent graph (app/agent/graph.py) can stop after masking when needs_review is true.
    """
    text = "\n".join(line.text for line in mask.ocr_lines)
    doc_type = detect_doc_type(text)
    result = DocResult(mask=mask, doc_type=doc_type, fields=extract_fields(doc_type, mask.ocr_lines),
                       mentions_aadhaar=mentions_aadhaar(text))
    mask.ocr_lines = []  # done with the text: drop it now
    return result
