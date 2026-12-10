"""Phase 5: the agent flow, built with LangGraph. It only wires the existing functions together.

The user checks the details we read BETWEEN the two steps (human-in-the-loop), so there are 2 runs:

  Run A, upload (one per photo):
      mask ─┬─ needs_review? ──> retake  (stop: "please retake a clearer photo"; nothing else runs)
            └─> extract ─┬─ low confidence + not Aadhaar + cloud enabled? ──> cloud_ocr ──> form
                         └──────────────────────────────────────────────────────────────> form
  Run B, confirm (the user pressed "These details are correct" on every document):
      compare (name / DOB / gender) ──> validity (missing, expiry) ──> eligibility ──> explain ──> report

Why 2 graphs and no LangGraph checkpointer: a checkpointer would keep the state (names, photos) on the
server while the user is reading the form. "Check and forget" means the confirmed details live only in the
browser, which sends them back for Run B. Each run's state is dropped when the request ends.

Logs: only step names + timings (and counts in app/web/routes.py). Never names, values or OCR text.
LangSmith tracing (LangGraph's cloud tracer) would upload the whole state, names included, so it is forced
OFF here, before LangGraph is imported, whatever the environment says.
"""
import asyncio
import base64
import logging
import os
import time
from typing import TypedDict

os.environ.update({"LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false", "LANGCHAIN_TRACING": "false"})

from langgraph.graph import END, START, StateGraph  # noqa: E402  (must come after the tracing switch)

from app.agent.final_report import build_report
from app.config import get_settings
from app.eligibility.engine import check_eligibility, default_schemes
from app.schemes.catalog import can_check
from app.extract.cloud_ocr import LOW_CONFIDENCE, cloud_allowed, improve_with_cloud
from app.extract.pipeline import DocResult, read_masked
from app.matching.compare import agreement, check_dob, check_gender, check_names, make_docs
from app.matching.validity import check_expiry, check_missing, default_rules
from app.privacy.aadhaar_mask import MaskResult, mask_image
from app.rag.explain import explain

logger = logging.getLogger(__name__)

# OCR is heavy; the free server has little RAM. At most 2 photos are masked at the same time.
OCR_SLOTS = asyncio.Semaphore(2)


def _timed(name: str, fn):
    """Wrap a node so its run time is logged (step name + milliseconds only, never any content)."""
    async def node(state):
        start = time.perf_counter()
        try:
            out = fn(state)
            return await out if asyncio.iscoroutine(out) else out
        finally:
            logger.info("agent step=%s ms=%d", name, (time.perf_counter() - start) * 1000)
    return node


def mask_info(res: MaskResult) -> dict:
    """What the browser may see about the masking. Fail closed: a needs_review image is never sent back."""
    return {
        "count": res.numbers,
        "confirmed": res.confirmed,
        "possible": res.possible,
        "vids": res.vids,
        "qr_codes": res.qr_codes,
        "needs_review": res.needs_review,
        "image": base64.b64encode(res.image).decode() if res.image else None,
        "mime": "image/jpeg",
    }


# ======================= Run A: upload one photo =======================

class UploadState(TypedDict, total=False):
    image: bytes | None  # the original photo; set to None right after masking
    mask: MaskResult
    doc: DocResult
    cloud_used: bool
    result: dict  # what the endpoint returns for this photo


async def _mask(state: UploadState) -> dict:
    async with OCR_SLOTS:  # mask_image = the only OCR run; raises ValueError if it isn't an image
        mask = await asyncio.to_thread(mask_image, state["image"])
    return {"mask": mask, "image": None}  # drop the original photo from the state


def _after_mask(state: UploadState) -> str:
    return "retake" if state["mask"].needs_review else "extract"


def _retake(state: UploadState) -> dict:
    """Fail closed: we couldn't hide the Aadhaar number. Stop here; no fields, no cloud, no image back."""
    mask = state["mask"]
    mask.ocr_lines = []
    return {"result": {**mask_info(mask), "retake": True, "doc_type": None, "fields": {}, "confidence": 0.0}}


def _extract(state: UploadState) -> dict:
    return {"doc": read_masked(state["mask"])}  # also drops the OCR text from the mask


def wants_cloud(doc: DocResult) -> bool:
    """Low local confidence AND every privacy rule of the cloud fallback allows it (never Aadhaar, never
    unknown, never a needs_review image, cloud switched on). improve_with_cloud checks the same rules again."""
    return cloud_allowed(doc, get_settings()) and doc.confidence < LOW_CONFIDENCE


def _after_extract(state: UploadState) -> str:
    return "cloud_ocr" if wants_cloud(state["doc"]) else "form"


async def _cloud_ocr(state: UploadState) -> dict:
    return {"cloud_used": await improve_with_cloud(state["doc"])}


def _form(state: UploadState) -> dict:
    """The editable "Please check these details" form for the browser."""
    doc = state["doc"]
    return {"result": {**mask_info(doc.mask), "retake": False, "doc_type": doc.doc_type, "fields": doc.fields,
                       "confidence": round(doc.confidence, 2)}}


def build_upload_graph():
    g = StateGraph(UploadState)
    for name, fn in (("mask", _mask), ("retake", _retake), ("extract", _extract), ("cloud_ocr", _cloud_ocr),
                     ("form", _form)):
        g.add_node(name, _timed(name, fn))
    g.add_edge(START, "mask")
    g.add_conditional_edges("mask", _after_mask, ["retake", "extract"])
    g.add_conditional_edges("extract", _after_extract, ["cloud_ocr", "form"])
    g.add_edge("cloud_ocr", "form")
    g.add_edge("retake", END)
    g.add_edge("form", END)
    return g.compile()  # no checkpointer: nothing is kept after the run


UPLOAD_GRAPH = build_upload_graph()


async def run_upload(image: bytes) -> dict:
    """Run A for one photo. Returns the form (or the retake result). ValueError if it isn't an image."""
    state = await UPLOAD_GRAPH.ainvoke({"image": image})
    return state["result"]


# ======================= Run B: confirmed details -> final report =======================

class CheckState(TypedDict, total=False):
    documents: list[dict]  # [{"doc_type", "fields"}] as the user confirmed them (from the browser)
    scheme_id: str
    answers: dict  # the page's questions only: course level, school, college type ...
    want_explanation: bool
    today: object  # date | None (tests and the eval fix "today" so expiry results don't change)
    doc_items: list[dict]
    agreement: dict  # anonymous pairwise pass/warn/fail (for the odd-one-out vote)
    skipped: list[dict]
    eligibility: dict
    explanation: dict | None
    report: dict


def _compare(state: CheckState) -> dict:
    docs = make_docs(state["documents"])
    return {"doc_items": check_names(docs) + check_dob(docs) + check_gender(docs), "agreement": agreement(docs)}


def _validity(state: CheckState) -> dict:
    """Missing documents + expiry (same order as Phase 3's run_checks: missing, compare, expiry; problems first)."""
    rules = default_rules()[state["scheme_id"]]
    docs = make_docs(state["documents"])
    expiry, skipped = check_expiry(docs, rules, state.get("today"))
    items = check_missing(docs, rules) + state["doc_items"] + expiry
    order = {"fail": 0, "warn": 1, "pass": 2}
    return {"doc_items": sorted(items, key=lambda i: order[i["status"]]), "skipped": skipped}


def answers_from_documents(documents: list[dict], answers: dict) -> dict:
    """Gender, community and income come from the CONFIRMED forms (Aadhaar / community / income certificate)."""
    docs = make_docs(documents)

    def first(doc_type: str, field: str):
        return next((d.value(field) for d in docs if d.doc_type == doc_type and d.value(field) is not None), None)

    return {**answers, "gender": first("aadhaar", "gender"), "community": first("community", "community"),
            "annual_income": first("income", "annual_income")}


def _eligibility(state: CheckState) -> dict:
    scheme = default_schemes()[state["scheme_id"]]
    return {"eligibility": check_eligibility(scheme, answers_from_documents(state["documents"], state["answers"]))}


async def _explain(state: CheckState) -> dict:
    """Gemini gets only anonymous codes + official text (see app/rag/explain.py); static text on any error."""
    if not state.get("want_explanation", True):
        return {"explanation": None}
    return {"explanation": await explain(default_schemes()[state["scheme_id"]], state["eligibility"])}


def _report(state: CheckState) -> dict:
    sid = state["scheme_id"]
    return {"report": build_report(default_rules()[sid], default_schemes()[sid], state["doc_items"],
                                   state["skipped"], state["eligibility"], state["explanation"],
                                   state.get("agreement"))}


def build_check_graph():
    g = StateGraph(CheckState)
    steps = (("compare", _compare), ("validity", _validity), ("eligibility", _eligibility), ("explain", _explain),
             ("report", _report))
    for name, fn in steps:
        g.add_node(name, _timed(name, fn))
    g.add_edge(START, steps[0][0])
    for (a, _), (b, _) in zip(steps, steps[1:]):
        g.add_edge(a, b)
    g.add_edge(steps[-1][0], END)
    return g.compile()


CHECK_GRAPH = build_check_graph()


def known_scheme(scheme_id: str) -> bool:
    """Both rule loaders must know it (document rules + eligibility rules come from the same YAML), and the scheme
    must offer the document check (browse_only schemes, e.g. for under-18 school students, never do)."""
    return scheme_id in default_rules() and scheme_id in default_schemes() and can_check(scheme_id)


async def run_check(documents: list[dict], scheme_id: str, answers: dict, want_explanation: bool = True,
                    today=None) -> dict:
    """Run B. Returns the final report (codes, static texts and official links only)."""
    state = await CHECK_GRAPH.ainvoke({"documents": documents, "scheme_id": scheme_id, "answers": answers,
                                       "want_explanation": want_explanation, "today": today})
    return state["report"]
