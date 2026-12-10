"""Website routes. "Check and forget": no login, no cookies, nothing personal stored."""
import hashlib
import json
import logging
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, urlencode, urlparse

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from xml.sax.saxutils import escape as xml_escape
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartParser

from app.agent.combined_report import MAX_SCHEMES, run_combined
from app.agent.graph import answers_from_documents, known_scheme, run_check, run_upload
from app.config import get_settings
from app.matching.validity import default_rules
from app.schemes.catalog import all_schemes, can_check, get_scheme, how_to_apply_steps
from app.schemes.status import applications_closed, checked_date, discovered, under_review
from app.schemes.finder import find_schemes
from app.schemes.schema import BENEFIT_TYPES, CATEGORY_LEVELS, Scheme
from app.schemes.who_text import who_can_apply, who_line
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


def _render(request: Request, name: str, lang: str, page: str, toggle_query: str = "", status_code: int = 200,
            **extra):
    """toggle_query = the page's own query (e.g. filters) kept by the language toggle, ending in "&"."""
    context = {"t": get_texts(lang), "page": page, "grievance_email": get_settings().grievance_email,
               "css_version": CSS_VERSION, "toggle_query": toggle_query, "meta_description": None,
               # The check page's picker: only schemes that offer the document check (never information-only ones).
               "schemes": [r for r in default_rules().values() if can_check(r.id)], **extra}
    return templates.TemplateResponse(request, name, context, status_code=status_code)


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, lang: str = "en"):
    # The browse button shows how many schemes we've checked (every active scheme in the catalog).
    return _render(request, "index.html", lang, "/", checked_count=len(browse()))


@router.get("/privacy", response_class=HTMLResponse)
async def privacy(request: Request, lang: str = "en"):
    return _render(request, "privacy.html", lang, "/privacy")


# ---------- Milestone 4: browse the schemes (no upload, no JavaScript needed) ----------
# Filters are URL query parameters, so a filtered list can be shared as a link. Nothing is logged or stored.

BROWSE_GROUPS = ("girls", "bc_mbc_dnc", "sc_st", "minority", "differently_abled", "first_graduate", "merit")
MAX_SEARCH = 60


def _text(value) -> list[str]:
    """A YAML text that may be one string or a list of sentences -> list of sentences."""
    return value if isinstance(value, list) else [value]


def _badge(scheme: Scheme) -> str:
    """Which mode badge: the "(school students)" words only for a school-only scheme."""
    if scheme.mode == "browse_and_check":
        return "browse_and_check"
    return "browse_only" if scheme.level == "school" else "browse_only_other"


def _squash(text: str) -> str:
    return "".join(text.casefold().split())


def _matches(scheme: Scheme, q: str) -> bool:
    """Search in the English AND the Tamil name, ignoring case and spaces ("pudhumaipenn" finds it too)."""
    return not q or any(_squash(q) in _squash(name) for name in (scheme.name_en, scheme.name_ta))


def browse(level: str = "", group: str = "", benefit: str = "", q: str = "") -> list[Scheme]:
    """Active schemes in every chosen category whose name contains q. Unknown filter values are ignored."""
    return [s for s in all_schemes() if s.status == "active"
            and (not level or level in s.categories.level)
            and (not group or group in s.categories.group)
            and (not benefit or benefit in s.categories.benefit_type)
            and _matches(s, q)]


MYSCHEME_URL = "https://www.myscheme.gov.in"  # the Government of India's official scheme search


@router.get("/schemes", response_class=HTMLResponse)
async def schemes_page(request: Request, lang: str = "en", level: str = "", group: str = "", benefit: str = "",
                       q: str = ""):
    level = level if level in CATEGORY_LEVELS else ""
    group = group if group in BROWSE_GROUPS else ""
    benefit = benefit if benefit in BENEFIT_TYPES else ""
    q = " ".join(q.split())[:MAX_SEARCH]
    t = get_texts(lang)
    ta = t["html_lang"] == "ta"
    cards = [{"id": s.id, "name": s.name_ta if ta else s.name_en, "mode": s.mode, "badge": _badge(s), "who": who_line(s, lang),
              "benefit": " ".join(_text(s.benefits_ta if ta else s.benefits_en)),
              "under_review": under_review(s.id), "closed": applications_closed(s)}
             for s in browse(level, group, benefit, q)]
    # Discovery tier: official links only, no rules, never in the finder or a report.
    also = [{"name": d["name"], "url": d["url"], "department": d["department_ta" if ta else "department_en"]}
            for d in discovered(all_schemes())]
    chosen = {k: v for k, v in (("level", level), ("group", group), ("benefit", benefit), ("q", q)) if v}
    checked = str(len(browse()))  # every active scheme in the catalog, whatever the filters
    b = t["browse"]
    request_mail = "mailto:" + get_settings().grievance_email + "?" + urlencode(
        {"subject": b["request_subject"]}, quote_via=quote)
    return _render(request, "schemes.html", lang, "/schemes",
                   toggle_query=urlencode(chosen) + "&" if chosen else "",
                   meta_description=b["seo_list_description"].replace("{n}", checked),
                   page_title=b["page_title"].replace("{n}", checked),
                   seo_title=b["seo_list_title"].replace("{n}", checked), request_mail=request_mail,
                   cards=cards, chosen=chosen, levels=CATEGORY_LEVELS, groups=BROWSE_GROUPS,
                   benefit_types=BENEFIT_TYPES, also=also, myscheme_url=MYSCHEME_URL)


MAX_DESCRIPTION = 160  # search engines show about this many characters


def meta_description(scheme: Scheme, lang: str) -> str:
    """For search results: the one-line "who it's for" (made from the rules) + the benefit, in the page's
    language, cut at a word near 160 characters."""
    ta = get_texts(lang)["html_lang"] == "ta"
    benefit = " ".join(_text(scheme.benefits_ta if ta else scheme.benefits_en))
    text = " ".join(f"{who_line(scheme, lang)}. {benefit}".split())
    if len(text) <= MAX_DESCRIPTION:
        return text
    return text[:MAX_DESCRIPTION - 1].rsplit(" ", 1)[0].rstrip(" ,.;:·") + "…"


def _source_dates(scheme: Scheme) -> list[dict]:
    """Each official source with the date it was checked: the newest verified_on of the rules quoting it,
    else the date the whole scheme was checked."""
    quoted: dict[str, object] = {}
    for v in scheme.who:
        for c in v.conditions:
            if c.source_url not in quoted or c.verified_on > quoted[c.source_url]:
                quoted[c.source_url] = c.verified_on
    return [{"url": url, "host": urlparse(url).hostname, "date": str(quoted.get(url, scheme.catalog_verified_on))}
            for url in scheme.sources]


@router.get("/schemes/{scheme_id}", response_class=HTMLResponse)
async def scheme_page(request: Request, scheme_id: str, lang: str = "en"):
    scheme = get_scheme(scheme_id)
    if scheme is None or scheme.status != "active":
        return _render(request, "scheme.html", lang, "/schemes", status_code=404, s=None)
    t = get_texts(lang)
    ta = t["html_lang"] == "ta"
    docs = scheme.documents_required
    detail = {
        "id": scheme.id, "mode": scheme.mode, "badge": _badge(scheme),
        "name": scheme.name_ta if ta else scheme.name_en,
        "department": scheme.department_ta if ta else scheme.department_en,
        "who": who_can_apply(scheme, lang),
        "benefits": _text(scheme.benefits_ta if ta else scheme.benefits_en),
        "checkable": [d.doc for d in docs if d.use == "checkable"],
        "bring": [d.doc for d in docs if d.use == "reminder_only"],
        "docs_unconfirmed": scheme.documents_status == "needs_confirmation",
        "docs_note": (scheme.documents_note_ta if ta else scheme.documents_note_en)
        if scheme.documents_status == "needs_confirmation" else None,
        "channel": scheme.how_to_apply.channel,
        "portal_url": scheme.how_to_apply.portal_url,
        "steps": how_to_apply_steps(scheme, lang),
        "deadline": str(scheme.deadline.date) if scheme.deadline else None,
        "notes": [n.text_ta if ta else n.text_en for n in scheme.notes],
        "latest_update": {"url": scheme.latest_update.source_url, "as_of": scheme.latest_update.as_of,
                          "title": scheme.latest_update.title_ta if ta else scheme.latest_update.title_en}
        if scheme.latest_update else None,
        "sources": _source_dates(scheme),
        "under_review": under_review(scheme.id),
        "closed": applications_closed(scheme),
        "checked": checked_date(scheme),
    }
    return _render(request, "scheme.html", lang, f"/schemes/{scheme.id}", s=detail,
                   meta_description=meta_description(scheme, lang))


# ---------- search engines (free: Google finds the scheme pages by itself) ----------

def _site(request: Request) -> str:
    """The site's address as the visitor used it (on Render, uvicorn trusts the proxy's https header)."""
    return str(request.base_url)


@router.get("/sitemap.xml")
async def sitemap(request: Request) -> Response:
    """Home, /schemes and every active scheme page, each in English and Tamil."""
    site = _site(request)
    pages = [("", None), ("schemes", None)] + [(f"schemes/{s.id}", s.catalog_verified_on) for s in all_schemes()
                                                if s.status == "active"]
    rows = []
    for path, lastmod in pages:
        for lang in ("en", "ta"):
            row = f"  <url><loc>{xml_escape(f'{site}{path}?lang={lang}')}</loc>"
            if lastmod:
                row += f"<lastmod>{lastmod}</lastmod>"
            rows.append(row + "</url>")
    body = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n")
    return Response(body, media_type="application/xml")


@router.get("/robots.txt", response_class=PlainTextResponse)
async def robots(request: Request) -> str:
    return f"User-agent: *\nAllow: /\nDisallow: /api/\nSitemap: {_site(request)}sitemap.xml\n"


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
    course_level: Literal["class_11_12", "iti", "diploma", "ug", "pg"] | None = None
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


# ---------- Milestone 4: "I don't know my scheme" (suitable schemes from the confirmed documents) ----------

class SuitableAnswers(BaseModel):
    """Only the finder's questions (app/schemes/finder.py QUESTIONS). Gender, community and income come from
    the confirmed documents, never from here."""
    model_config = ConfigDict(extra="forbid")
    course_level: Literal["class_11_12", "iti", "diploma", "ug", "pg"] | None = None
    govt_school_6_12: Literal["government", "rte_then_government", "aided", "no"] | None = None
    college_type: Literal["government", "aided", "self_financing"] | None = None
    ug_course: Literal["degree_3yr", "professional_4yr"] | None = None
    seat_quota: Literal["government", "management"] | None = None
    first_graduate: Literal["yes", "no"] | None = None
    hostel_type: Literal["paid_college_hostel", "government_hostel", "day_scholar"] | None = None
    medium_of_instruction: Literal["tamil", "english", "other"] | None = None
    admitted_via_counselling: Literal["yes", "no"] | None = None
    course_stream: Literal["engineering", "arts_science", "medical", "law", "other"] | None = None
    christian_adi_dravidar: Literal["yes", "no"] | None = None


class SuitableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: bool
    adult: bool
    documents: list[CheckDocument] = Field(min_length=1, max_length=MAX_FILES)
    answers: SuitableAnswers = Field(default_factory=SuitableAnswers)


@router.post("/api/suitable", max_body_size=MAX_CHECK_BYTES)
async def api_suitable(request: Request) -> dict:
    """Confirmed details + answers -> the questions worth asking and the suitable schemes. Nothing is stored.

    The answer holds scheme ids, counts, codes and static EN + TA texts only, never the user's values.
    """
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > MAX_CHECK_BYTES:
        raise _error(413, "too_big")
    try:
        req = SuitableRequest.model_validate(json.loads(await request.body()))
    except (ValueError, ValidationError):
        raise _error(422, "bad_request")
    if not (req.consent and req.adult):
        raise _error(400, "consent_required")
    documents = [d.model_dump() for d in req.documents]
    profile = answers_from_documents(documents, req.answers.model_dump())
    uploaded = {d["doc_type"] for d in documents}
    del req, documents
    result = find_schemes(profile, uploaded)
    del profile  # drop the personal details as soon as we're done

    # Log only counts, never answers, names or values.
    logger.info("suitable: questions=%d likely=%d possible=%d not_eligible=%d", len(result["questions"]),
                len(result["likely"]), len(result["possible"]), len(result["not_eligible"]))
    return result


# ---------- Milestone 4 Stage C: one report for the 1-3 schemes the student ticked ----------

class CombinedRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent: bool
    adult: bool
    schemes: list[Annotated[str, StringConstraints(max_length=60)]] = Field(min_length=1, max_length=MAX_SCHEMES)
    documents: list[CheckDocument] = Field(min_length=1, max_length=MAX_FILES)
    answers: SuitableAnswers = Field(default_factory=SuitableAnswers)
    explain: bool = True


@router.post("/api/report/combined", max_body_size=MAX_CHECK_BYTES)
async def api_report_combined(request: Request) -> dict:
    """Confirmed details + 1-3 schemes -> one report: document problems once, then a section per scheme.

    Nothing is stored. The answer holds codes, static EN + TA texts, official links and numbers only; the page
    adds the user's own values (and the "Type exactly this" box) locally. At most one Gemini call.
    """
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > MAX_CHECK_BYTES:
        raise _error(413, "too_big")
    try:
        req = CombinedRequest.model_validate(json.loads(await request.body()))
    except (ValueError, ValidationError):
        raise _error(422, "bad_request")
    if not (req.consent and req.adult):
        raise _error(400, "consent_required")
    if len(set(req.schemes)) != len(req.schemes) or not all(known_scheme(s) for s in req.schemes):
        raise _error(400, "unknown_scheme")  # also refuses browse_only schemes

    documents = [d.model_dump() for d in req.documents]
    scheme_ids, answers, want_explanation = req.schemes, req.answers.model_dump(), req.explain
    del req
    report = await run_combined(documents, scheme_ids, answers, want_explanation)
    del documents, answers

    # Log only ids, statuses and counts, never names, dates or other values.
    logger.info("combined report: schemes=%s statuses=%s doc_fail=%d doc_warn=%d", ",".join(scheme_ids),
                ",".join(s["status"] for s in report["schemes"]), report["documents"]["counts"]["fail"],
                report["documents"]["counts"]["warn"])
    return report
