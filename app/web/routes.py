"""Website routes. "Check and forget": no login, no cookies, nothing personal stored."""
import hashlib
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

from app.agent.graph import known_scheme, run_check, run_upload
from app.config import get_settings
from app.matching.validity import default_rules
from app.web.ratelimit import RateLimiter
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

# Protect the free tier: each IP may upload 10 times in 10 minutes (on /api/extract).
# 60 uploads per 10 minutes per IP. Photos are now added one at a time (phone camera), and a whole college
# on one Wi-Fi shares one public IP, so 10 was too low for a real pilot. Still protects the free tier.
UPLOAD_LIMIT, UPLOAD_WINDOW_S = 60, 600
upload_limiter = RateLimiter(UPLOAD_LIMIT, UPLOAD_WINDOW_S)

# Changes whenever app.css changes, so phones never keep an old cached stylesheet.
CSS_VERSION = hashlib.sha256((Path(__file__).parent / "static" / "app.css").read_bytes()).hexdigest()[:8]


def _render(request: Request, name: str, lang: str, page: str):
    context = {"t": get_texts(lang), "page": page, "grievance_email": get_settings().grievance_email,
               "css_version": CSS_VERSION,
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


def _check_rate_limit(request: Request) -> None:
    """429 with a friendly code if this IP uploaded too often. Checked before reading the body (cheap).

    On Render, uvicorn must trust the proxy's X-Forwarded-For (see Dockerfile: --forwarded-allow-ips),
    otherwise every visitor shares the proxy's IP and one busy user would block everybody.
    """
    ip = request.client.host if request.client else "unknown"
    if not upload_limiter.allow(ip):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "index": None},
                            headers={"Retry-After": str(upload_limiter.retry_after(ip))})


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


# max_body_size: FastAPI also stops reading if the body grows past the limit while arriving.
@router.post("/api/extract", max_body_size=MAX_BODY_BYTES)
async def api_extract(request: Request) -> dict:
    """Mask + read up to 5 photos: document type and fields for each. Nothing is saved.

    Each photo goes through Run A of the agent graph (app/agent/graph.py): mask -> (needs_review? stop and
    ask for a retake) -> extract -> (cloud OCR only if allowed) -> editable form.
    The user checks and fixes the fields on the page (human-in-the-loop), then the page calls /api/report.
    """
    _check_rate_limit(request)
    images = await _read_images(request)
    results = []
    try:
        for i, data in enumerate(images, start=1):
            try:
                results.append(await run_upload(data))
            except ValueError:
                raise _error(422, "unreadable", i)
    finally:
        images.clear()

    # Log only counts and document types, never names, numbers or any text read from the images.
    logger.info("extract: %d image(s), types=%s, %d need review", len(results),
                ",".join(r["doc_type"] or "retake" for r in results), sum(r["needs_review"] for r in results))
    return {"results": results}


# ---------- The full report (Run B of the agent graph): JSON of user-confirmed details, no images ----------

MAX_CHECK_BYTES = 16 * 1024
FieldValue = Annotated[str, StringConstraints(max_length=120)] | int | None


class CheckDocument(BaseModel):
    doc_type: Literal["aadhaar", "community", "income", "marksheet"]
    fields: dict[Annotated[str, StringConstraints(max_length=30)], FieldValue] = Field(default_factory=dict,
                                                                                       max_length=10)


class ReportAnswers(BaseModel):
    """The page's questions only. Gender, community and income are taken from the confirmed documents."""
    model_config = ConfigDict(extra="forbid")
    course_level: Literal["class_11_12", "diploma", "ug", "pg"] | None = None
    govt_school_6_12: Literal["government", "rte_then_government", "aided", "no"] | None = None
    college_type: Literal["government", "aided", "self_financing"] | None = None
    first_graduate: Literal["yes", "no"] | None = None
    ug_course: Literal["degree_3yr", "professional_4yr"] | None = None
    seat_quota: Literal["government", "management"] | None = None


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: bool
    adult: bool
    scheme: str
    documents: list[CheckDocument] = Field(min_length=1, max_length=MAX_FILES)
    answers: ReportAnswers = Field(default_factory=ReportAnswers)
    explain: bool = True


@router.post("/api/report", max_body_size=MAX_CHECK_BYTES)
async def api_report(request: Request) -> dict:
    """Confirmed details -> final readiness report (score, status, fix plan). Nothing is stored.

    The answer holds codes, static EN + TA texts and official links only; the page adds the user's own
    values next to each step locally. Gemini (explanation) gets only anonymous codes + official text.
    """
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > MAX_CHECK_BYTES:
        raise _error(413, "too_big")
    try:
        req = ReportRequest.model_validate(json.loads(await request.body()))
    except (ValueError, ValidationError):
        raise _error(422, "bad_request")
    if not (req.consent and req.adult):
        raise _error(400, "consent_required")
    if not known_scheme(req.scheme):
        raise _error(400, "unknown_scheme")

    documents = [d.model_dump() for d in req.documents]
    scheme_id, answers, want_explanation = req.scheme, req.answers.model_dump(), req.explain
    del req
    report = await run_check(documents, scheme_id, answers, want_explanation)
    del documents, answers  # drop the personal details as soon as we're done

    # Log only the scheme id, status and counts, never names, dates or other values.
    logger.info("report: scheme=%s status=%s score=%d fail=%d warn=%d confirm=%d", report["scheme"],
                report["status"], report["score"], *(report["counts"][k] for k in ("fail", "warn", "confirm")))
    return report
