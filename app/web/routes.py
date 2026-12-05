"""Website routes. "Check and forget": no login, no cookies, nothing personal stored."""
import asyncio
import base64
import json
import logging
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser

from app.config import get_settings
from app.eligibility.engine import check_eligibility, default_schemes
from app.eligibility.messages import condition_text
from app.extract.cloud_ocr import improve_with_cloud
from app.extract.pipeline import read_document
from app.matching.report import run_checks
from app.matching.validity import default_rules
from app.privacy.aadhaar_mask import MaskResult, mask_image
from app.rag.explain import explain
from app.web.texts import get_texts

router = APIRouter()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
logger = logging.getLogger(__name__)

MAX_FILES = 5
MAX_FILE_BYTES = 5 * 1024 * 1024  # 5 MB each
MAX_BODY_BYTES = MAX_FILES * MAX_FILE_BYTES + 64 * 1024  # all files + form overhead

# Starlette normally writes uploads over 1 MB to a temp file ON DISK. Raise that limit to the
# biggest body we accept, so uploads always stay in memory (privacy rule: no disk writes).
MultiPartParser.spool_max_size = MAX_BODY_BYTES

# Only allow images whose first bytes really are JPG/PNG (the browser's "type" can lie).
_MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png"}

# OCR is heavy; the free server has little RAM. Mask at most 2 uploads at the same time.
_ocr_slots = asyncio.Semaphore(2)


def _render(request: Request, name: str, lang: str, page: str):
    context = {"t": get_texts(lang), "page": page, "grievance_email": get_settings().grievance_email,
               "schemes": list(default_rules().values())}
    return templates.TemplateResponse(request, name, context)


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, lang: str = "en"):
    return _render(request, "index.html", lang, "/")


@router.get("/privacy", response_class=HTMLResponse)
async def privacy(request: Request, lang: str = "en"):
    return _render(request, "privacy.html", lang, "/privacy")


def _error(status: int, code: str, index: int | None = None) -> HTTPException:
    # `index` is the 1-based photo number. We never echo file names (they can contain names).
    return HTTPException(status_code=status, detail={"code": code, "index": index})


def _image_type(data: bytes) -> str | None:
    return next((mime for magic, mime in _MAGIC.items() if data.startswith(magic)), None)


async def _read_images(request: Request) -> list[bytes]:
    """Check the upload and return the image bytes (in memory). Raises HTTPException on any problem."""
    # 1. Refuse oversized requests before reading them.
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise _error(411, "length_required")
    if int(length) > MAX_BODY_BYTES:
        raise _error(413, "too_big")

    # 2. Read the form (in memory, see spool_max_size above). The user must have ticked both boxes.
    async with request.form(max_files=MAX_FILES + 1, max_fields=10) as form:
        if form.get("consent") != "yes" or form.get("adult") != "yes":
            raise _error(400, "consent_required")
        files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
        if not files:
            raise _error(400, "no_files")
        if len(files) > MAX_FILES:
            raise _error(400, "too_many")

        # 3. Check every file first, so a bad one doesn't waste OCR time on the others.
        images = []
        for i, f in enumerate(files, start=1):
            data = await f.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise _error(413, "too_big", i)
            if _image_type(data) is None:
                raise _error(415, "bad_type", i)
            images.append(data)
    return images


def _mask_info(res: MaskResult) -> dict:
    return {
        "count": res.numbers,
        "confirmed": res.confirmed,
        "possible": res.possible,
        "vids": res.vids,
        "qr_codes": res.qr_codes,
        "needs_review": res.needs_review,
        # Fail closed: a needs_review image never leaves the server (res.image is None).
        "image": base64.b64encode(res.image).decode() if res.image else None,
        "mime": "image/jpeg",
    }


# max_body_size: FastAPI also stops reading if the body grows past the limit while arriving.
@router.post("/api/mask", max_body_size=MAX_BODY_BYTES)
async def api_mask(request: Request) -> dict:
    """Mask Aadhaar numbers in up to 5 JPG/PNG photos. Everything stays in memory; nothing is saved."""
    images = await _read_images(request)

    # 4. Mask each image in a worker thread (OCR is slow and would block other users).
    results = []
    try:
        for i, data in enumerate(images, start=1):
            async with _ocr_slots:
                try:
                    res = await asyncio.to_thread(mask_image, data)
                except ValueError:
                    raise _error(422, "unreadable", i)
            res.ocr_lines = []  # this endpoint doesn't use the text: drop it
            results.append(_mask_info(res))
            del res
    finally:
        images.clear()  # drop the originals as soon as we're done

    # Log only numbers, never image data or text read from the images.
    logger.info("mask: %d image(s), %d number(s) masked, %d need review", len(results),
                sum(r["count"] for r in results), sum(r["needs_review"] for r in results))
    return {"results": results}


@router.post("/api/extract", max_body_size=MAX_BODY_BYTES)
async def api_extract(request: Request) -> dict:
    """Mask + read up to 5 photos: document type and fields for each. Nothing is saved.

    OCR runs once per image (inside mask_image); the same text is used for the fields.
    The user checks and fixes the fields on the page (human-in-the-loop).
    """
    images = await _read_images(request)
    results = []
    try:
        for i, data in enumerate(images, start=1):
            async with _ocr_slots:
                try:
                    doc = await asyncio.to_thread(read_document, data)
                except ValueError:
                    raise _error(422, "unreadable", i)
            await improve_with_cloud(doc)  # does nothing unless every cloud rule allows it
            results.append({**_mask_info(doc.mask), "doc_type": doc.doc_type, "fields": doc.fields,
                            "confidence": round(doc.confidence, 2)})
            del doc
    finally:
        images.clear()

    # Log only counts and document types, never names, numbers or any text read from the images.
    logger.info("extract: %d image(s), types=%s, %d need review", len(results),
                ",".join(r["doc_type"] for r in results), sum(r["needs_review"] for r in results))
    return {"results": results}


# ---------- Phase 3: mismatch check on the details the user confirmed (JSON, no images) ----------

MAX_CHECK_BYTES = 16 * 1024
FieldValue = Annotated[str, StringConstraints(max_length=120)] | int | None


class CheckDocument(BaseModel):
    doc_type: Literal["aadhaar", "community", "income", "marksheet"]
    fields: dict[Annotated[str, StringConstraints(max_length=30)], FieldValue] = Field(default_factory=dict,
                                                                                       max_length=10)


class CheckRequest(BaseModel):
    consent: bool
    adult: bool
    lang: str = "en"
    scheme: str | None = None
    documents: list[CheckDocument] = Field(min_length=1, max_length=MAX_FILES)


@router.post("/api/check", max_body_size=MAX_CHECK_BYTES)
async def api_check(request: Request) -> dict:
    """Compare the confirmed details across documents. Nothing is stored.

    The answer has codes, document types and static texts only: no name or date is echoed back
    (not even in error messages, which is why we validate by hand instead of FastAPI's default 422).
    """
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > MAX_CHECK_BYTES:
        raise _error(413, "too_big")
    try:
        req = CheckRequest.model_validate(json.loads(await request.body()))
    except (ValueError, ValidationError):  # bad JSON or wrong shape
        raise _error(422, "bad_request")
    if not (req.consent and req.adult):
        raise _error(400, "consent_required")
    rules = None
    if req.scheme:
        rules = default_rules().get(req.scheme)
        if rules is None:
            raise _error(400, "unknown_scheme")

    report = run_checks([d.model_dump() for d in req.documents], rules, req.lang)
    del req  # drop the personal details as soon as we're done

    # Log only counts and the scheme id, never names, dates or other values.
    logger.info("check: scheme=%s, %d pass, %d warn, %d fail", report["scheme"], *report["counts"].values())
    return report


# ---------- Phase 4: eligibility (rule engine + RAG explanation) ----------

class EligibilityAnswers(BaseModel):
    """Only these fields are accepted (extra="forbid"): no names, no dates, no free text."""
    model_config = ConfigDict(extra="forbid")
    course_level: Literal["class_11_12", "diploma", "ug", "pg"] | None = None  # asked on the page
    govt_school_6_12: Literal["government", "rte_then_government", "aided", "no"] | None = None  # asked on the page
    college_type: Literal["government", "aided", "self_financing"] | None = None  # asked on the page
    first_graduate: Literal["yes", "no"] | None = None  # asked on the page
    ug_course: Literal["degree_3yr", "professional_4yr"] | None = None  # asked only when course level is UG
    seat_quota: Literal["government", "management"] | None = None  # asked only for self-financing colleges
    gender: Literal["female", "male", "transgender"] | None = None  # from the confirmed Aadhaar form
    community: Literal["BC", "MBC", "DNC", "SC", "ST", "OC"] | None = None  # from the community certificate
    annual_income: int | None = Field(default=None, ge=0, le=100_000_000)  # from the income certificate


class EligibilityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: bool
    adult: bool
    lang: str = "en"
    scheme: str
    answers: EligibilityAnswers
    explain: bool = True


@router.post("/api/eligibility", max_body_size=MAX_CHECK_BYTES)
async def api_eligibility(request: Request) -> dict:
    """Check the official rules for one scheme. Nothing is stored; the answer never echoes the user's values.

    The explanation (Gemini) gets only anonymous result codes + official text, never the answers.
    """
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > MAX_CHECK_BYTES:
        raise _error(413, "too_big")
    try:
        req = EligibilityRequest.model_validate(json.loads(await request.body()))
    except (ValueError, ValidationError):
        raise _error(422, "bad_request")
    if not (req.consent and req.adult):
        raise _error(400, "consent_required")
    scheme = default_schemes().get(req.scheme)
    if scheme is None:
        raise _error(400, "unknown_scheme")

    result = check_eligibility(scheme, req.answers.model_dump())
    lang, want_explanation = req.lang, req.explain
    del req  # drop the personal details: everything below uses codes only

    result["conditions"] = [{**c, **condition_text(c, lang)} for c in result["conditions"]]
    if want_explanation:
        result["explanation"] = await explain(scheme, result)
    logger.info("eligibility: scheme=%s version=%s result=%s", result["scheme"], result["version"], result["result"])
    return result
