"""Cloud OCR fallback (Mistral OCR). OFF by default.

It is used ONLY when ALL of these are true (fail closed: if any is false, nothing is sent):
  1. ENABLE_CLOUD_OCR=true and MISTRAL_API_KEY is set
  2. the document is a community / income certificate or a marksheet. NEVER an Aadhaar card,
     and never an "unknown" document (it might be an Aadhaar card we couldn't read)
  3. the page has no Aadhaar words at all (Aadhaar / ஆதார் / UIDAI / Government of India ...)
  4. the image is masked and needs_review is false (a needs_review image never leaves the server)
  5. our local OCR result is weak (average field confidence below LOW_CONFIDENCE)

Only the MASKED image is sent. Mistral's reply is masked again and parsed by the same templates.
Nothing is stored and the reply text is never logged.
"""
import base64
import logging

import httpx

from app.config import Settings, get_settings
from app.extract.fields import extract_fields
from app.extract.pipeline import DocResult
from app.privacy.aadhaar_mask import OcrLine, mask_text, mentions_aadhaar

logger = logging.getLogger(__name__)

MISTRAL_OCR_URL = "https://api.mistral.ai/v1/ocr"
MISTRAL_MODEL = "mistral-ocr-latest"
CLOUD_DOC_TYPES = ("community", "income", "marksheet")  # never "aadhaar" or "unknown"
LOW_CONFIDENCE = 0.6  # TODO(Phase 2): tune with the Tamil OCR test (local vs Mistral)
CLOUD_CONFIDENCE = 0.8  # Mistral gives no per-word score, so cloud fields get this fixed value
TIMEOUT_S = 30


def cloud_allowed(doc: DocResult, settings: Settings) -> bool:
    """Rules 1-4 above. True only if this image may be sent to the cloud at all."""
    return (
        settings.enable_cloud_ocr
        and bool(settings.mistral_api_key)
        and doc.doc_type in CLOUD_DOC_TYPES
        and not doc.mentions_aadhaar
        and not doc.mask.needs_review
        and doc.mask.image is not None
    )


async def _call_mistral(masked_jpeg: bytes, api_key: str) -> str:
    """Send ONE masked image to Mistral OCR, return the page text (markdown)."""
    payload = {
        "model": MISTRAL_MODEL,
        "document": {"type": "image_url",
                     "image_url": "data:image/jpeg;base64," + base64.b64encode(masked_jpeg).decode()},
    }
    async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
        r = await client.post(MISTRAL_OCR_URL, json=payload, headers={"Authorization": f"Bearer {api_key}"})
        r.raise_for_status()
        return "\n".join(page.get("markdown", "") for page in r.json().get("pages", []))


def _markdown_lines(markdown: str) -> list[OcrLine]:
    """Markdown -> plain lines. Table rows '| Name | X |' become 'Name : X'."""
    lines = []
    for raw in markdown.splitlines():
        text = raw.strip().strip("#*>").strip()
        if text.startswith("|"):
            cells = [c.strip() for c in text.strip("|").split("|") if c.strip() and set(c.strip()) - set("-: ")]
            text = " : ".join(cells)
        if text:
            lines.append(OcrLine(text=mask_text(text), conf=CLOUD_CONFIDENCE))
    return lines


async def improve_with_cloud(doc: DocResult, settings: Settings | None = None) -> bool:
    """Try the cloud fallback. Updates doc.fields in place; returns True if the cloud was called."""
    settings = settings or get_settings()
    if not cloud_allowed(doc, settings) or doc.confidence >= LOW_CONFIDENCE:
        return False
    try:
        markdown = await _call_mistral(doc.mask.image, settings.mistral_api_key)
    except (httpx.HTTPError, ValueError) as e:  # network error, bad status or bad JSON: keep local result
        logger.warning("cloud OCR failed: %s", type(e).__name__)
        return True
    lines = _markdown_lines(markdown)
    del markdown
    if mentions_aadhaar(" ".join(line.text for line in lines)):
        return True  # it was an Aadhaar page after all: don't use anything from it
    for name, cloud in extract_fields(doc.doc_type, lines, source="cloud").items():
        local = doc.fields.get(name)
        if cloud["value"] is not None and (local is None or local["confidence"] < cloud["confidence"]):
            doc.fields[name] = cloud
    return True
