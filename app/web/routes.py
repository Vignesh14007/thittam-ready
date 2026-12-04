"""Website routes. "Check and forget": no login, no cookies, nothing personal stored."""
import asyncio
import base64
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser

from app.config import get_settings
from app.privacy.aadhaar_mask import mask_image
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
    context = {"t": get_texts(lang), "page": page, "grievance_email": get_settings().grievance_email}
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


# max_body_size: FastAPI also stops reading if the body grows past the limit while arriving.
@router.post("/api/mask", max_body_size=MAX_BODY_BYTES)
async def api_mask(request: Request) -> dict:
    """Mask Aadhaar numbers in up to 5 JPG/PNG photos. Everything stays in memory; nothing is saved."""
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

    # 4. Mask each image in a worker thread (OCR is slow and would block other users).
    results = []
    try:
        for i, data in enumerate(images, start=1):
            async with _ocr_slots:
                try:
                    res = await asyncio.to_thread(mask_image, data)
                except ValueError:
                    raise _error(422, "unreadable", i)
            results.append({
                "count": res.numbers,
                "confirmed": res.confirmed,
                "possible": res.possible,
                "vids": res.vids,
                "qr_codes": res.qr_codes,
                "needs_review": res.needs_review,
                # Fail closed: a needs_review image never leaves the server (res.image is None).
                "image": base64.b64encode(res.image).decode() if res.image else None,
                "mime": "image/jpeg",
            })
            del res
    finally:
        images.clear()  # drop the originals as soon as we're done

    # Log only numbers, never image data or text read from the images.
    logger.info("mask: %d image(s), %d number(s) masked, %d need review", len(results),
                sum(r["count"] for r in results), sum(r["needs_review"] for r in results))
    return {"results": results}
