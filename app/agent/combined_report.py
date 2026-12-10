"""Milestone 4 Stage C: ONE report for 1-3 schemes the student ticked (from "Your suitable schemes").

  compare (name / DOB / gender + odd one out, ONCE) ──> schemes (per scheme: missing documents, expiry,
  eligibility, score) ──> explain (at most ONE Gemini call for all schemes) ──> report

Document problems don't depend on the scheme, so they are checked and shown once. They still count in every
scheme's readiness score (a name mismatch can get any application rejected). Missing documents, expiry and
eligibility depend on the scheme, so each scheme has its own section.

Like the one-scheme report: the output holds only codes, document types, static EN/TA texts, official links and
numbers, never a name, date or any value the user typed. No checkpointer, LangSmith off (see graph.py).
"""
from typing import TypedDict

from app.agent import graph as _graph  # noqa: F401  (sets the LangSmith-off switch before LangGraph loads)
from langgraph.graph import END, START, StateGraph

from app.agent.final_report import LANGS, _both, fix_plan, group_odd_ones, official_deadline, overall_status, \
    readiness_score, _elig_step
from app.agent.graph import _timed, answers_from_documents
from app.agent.summary import summary_line
from app.eligibility.engine import check_eligibility, default_schemes
from app.matching.compare import agreement, check_dob, check_gender, check_names, make_docs
from app.matching.report import add_texts
from app.matching.validity import check_expiry, check_missing, default_rules
from app.rag.explain import explain_many
from app.schemes.catalog import get_scheme, how_to_apply_steps

MAX_SCHEMES = 3
_ORDER = {"fail": 0, "warn": 1, "pass": 2}


class CombinedState(TypedDict, total=False):
    documents: list[dict]
    scheme_ids: list[str]
    answers: dict
    want_explanation: bool
    today: object
    shared: list[dict]       # document problems (scheme-independent), odd ones already grouped
    sections: list[dict]     # one per scheme
    eligibility: list[dict]  # engine results, for the one explanation
    explanation: dict | None
    report: dict


def _compare(state: CombinedState) -> dict:
    docs = make_docs(state["documents"])
    items = sorted(check_names(docs) + check_dob(docs) + check_gender(docs), key=lambda i: _ORDER[i["status"]])
    return {"shared": group_odd_ones(items, agreement(docs))}


def _how_to_apply(scheme) -> dict:
    return {"channel": scheme.how_to_apply.channel, "portal_url": scheme.how_to_apply.portal_url,
            "steps": _both(lambda lang: how_to_apply_steps(scheme, lang))}


def _section(sid: str, docs, profile: dict, shared: list[dict], today) -> tuple[dict, dict]:
    rules, engine, scheme = default_rules()[sid], default_schemes()[sid], get_scheme(sid)
    url = rules.source or engine.get("source")
    expiry, skipped = check_expiry(docs, rules, today)
    own = sorted(check_missing(docs, rules) + expiry, key=lambda i: _ORDER[i["status"]])
    elig = check_eligibility(engine, profile)
    not_eligible = [c for c in elig["conditions"] if c["result"] == "not_eligible"]
    steps = fix_plan(own, skipped, elig, url)
    to_confirm = [s for s in steps if s["priority"] == "confirm"]
    everything = shared + own  # document problems count in every scheme's score
    have = {d.doc_type for d in docs}
    ok = ([{"title": {lang: add_texts(i, lang)["title"] for lang in LANGS}} for i in own if i["status"] == "pass"]
          + [{"title": _elig_step(c, "ok", url)["title"]} for c in elig["conditions"] if c["result"] == "eligible"])
    section = {
        "scheme": sid,
        "scheme_name": {"en": scheme.name_en, "ta": scheme.name_ta},
        "status": overall_status(everything, elig, to_confirm),
        "score": readiness_score(everything, bool(not_eligible)),
        "not_eligible": [_elig_step(c, "not_eligible", url) for c in not_eligible],
        "steps": steps,
        "ok": ok,
        "counts": {"fail": sum(s["priority"] == "fail" for s in steps),
                   "warn": sum(s["priority"] == "warn" for s in steps), "confirm": len(to_confirm)},
        "documents": {"missing": [d for d in rules.required_documents if d not in have],
                      "bring": [d.doc for d in scheme.documents_required if d.use == "reminder_only"]},
        "how_to_apply": _how_to_apply(scheme),
        "deadline": official_deadline(engine),
        "source_url": url,
    }
    return section, elig


def _schemes(state: CombinedState) -> dict:
    docs = make_docs(state["documents"])
    profile = answers_from_documents(state["documents"], state["answers"])
    pairs = [_section(sid, docs, profile, state["shared"], state.get("today")) for sid in state["scheme_ids"]]
    return {"sections": [p[0] for p in pairs], "eligibility": [p[1] for p in pairs]}


async def _explain(state: CombinedState) -> dict:
    if not state.get("want_explanation", True):
        return {"explanation": None}
    engines = [default_schemes()[sid] for sid in state["scheme_ids"]]
    return {"explanation": await explain_many(list(zip(engines, state["eligibility"])))}


def _report(state: CombinedState) -> dict:
    shared = state["shared"]
    return {"report": {
        "documents": {
            "steps": fix_plan(shared, [], {"conditions": []}, None),
            "ok": [{"title": {lang: add_texts(i, lang)["title"] for lang in LANGS}}
                   for i in shared if i["status"] == "pass"],
            "counts": {s: sum(i["status"] == s for i in shared) for s in ("fail", "warn", "pass")},
        },
        "schemes": state["sections"],
        "explanation": state["explanation"],
        "summary": summary_line(state["eligibility"], shared),
    }}


def build_combined_graph():
    g = StateGraph(CombinedState)
    steps = (("compare", _compare), ("schemes", _schemes), ("explain", _explain), ("report", _report))
    for name, fn in steps:
        g.add_node(name, _timed(name, fn))
    g.add_edge(START, steps[0][0])
    for (a, _), (b, _) in zip(steps, steps[1:]):
        g.add_edge(a, b)
    g.add_edge(steps[-1][0], END)
    return g.compile()


COMBINED_GRAPH = build_combined_graph()


async def run_combined(documents: list[dict], scheme_ids: list[str], answers: dict, want_explanation: bool = True,
                       today=None) -> dict:
    state = await COMBINED_GRAPH.ainvoke({"documents": documents, "scheme_ids": scheme_ids, "answers": answers,
                                          "want_explanation": want_explanation, "today": today})
    return state["report"]
