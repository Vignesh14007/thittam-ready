"""Evaluate the scheme drafting tool against a scheme we already verified by hand.

    python eval/run_draft_eval.py                       # draft pudhumai_penn again with Gemini, then compare
    python eval/run_draft_eval.py --draft rules/drafts/pudhumai_penn_eval.yaml   # compare only (no Gemini)

The saved official texts of the reference scheme are COPIED to a temporary folder first, so data/go_pdfs/ is
never changed. The draft goes to rules/drafts/<id>.yaml only (never loaded by the app).

Conditions are compared by meaning, not by wording:
  matched      = same field, same check, same values, for at least one common student level
  wrong        = same field and level, but a different check or values (e.g. a missing / different value)
  missed       = a verified-file condition with no draft condition on that field and level
  extra        = a draft condition on a field the verified file doesn't use for that level
Differences in `when` / `unless` are listed as notes. Status is ignored: every draft condition is
needs_confirmation by design.
"""
import argparse
import asyncio
import json
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rag.store import SOURCES_DIR, parse_source  # noqa: E402
from app.schemes.catalog import load_file  # noqa: E402
from scripts import draft_scheme as ds  # noqa: E402

RULES = ROOT / "rules"


def _values(c: dict):
    v = c.get("value")
    return frozenset(v) if isinstance(v, list) else v


def _flat(scheme: dict) -> list[dict]:
    """Every condition with its version's student levels."""
    return [{**c, "levels": frozenset(v["student_levels"]), "version": v["id"]}
            for v in scheme.get("who") or [] for c in v.get("conditions") or []]


def _label(c: dict) -> str:
    cond = "".join(f" {k}={json.dumps(c[k], ensure_ascii=False)}" for k in ("when", "unless") if c.get(k))
    return (f"[{c['version']}: {','.join(sorted(c['levels']))}] {c['code']}: {c.get('field')} {c['check']} "
            f"{json.dumps(c.get('value'), ensure_ascii=False)}{cond}")


def compare(reference: dict, draft: dict) -> dict:
    """{matched, wrong, missed, extra, notes, levels}: lists of readable lines."""
    ref, got = _flat(reference), _flat(draft)
    out = {"matched": [], "wrong": [], "missed": [], "extra": [], "notes": []}
    used: set[int] = set()
    for r in ref:
        same_field = [(i, g) for i, g in enumerate(got) if g.get("field") == r.get("field") and g["levels"] & r["levels"]]
        exact = [(i, g) for i, g in same_field if g["check"] == r["check"] and _values(g) == _values(r)]
        if exact:
            i, g = next(((i, g) for i, g in exact if i not in used), exact[0])
            used.add(i)
            out["matched"].append(f"{_label(r)}  <->  {_label(g)}")
            if (g.get("when"), g.get("unless")) != (r.get("when"), r.get("unless")):
                out["notes"].append(f"when/unless differ: verified {_label(r)} | draft {_label(g)}")
        elif same_field:
            i, g = next(((i, g) for i, g in same_field if i not in used), same_field[0])
            used.add(i)
            out["wrong"].append(f"verified {_label(r)}  |  draft {_label(g)}")
        else:
            out["missed"].append(_label(r))
    for i, g in enumerate(got):
        if i in used:
            continue
        if any(r.get("field") == g.get("field") and r["levels"] & g["levels"] for r in ref):
            out["wrong"].append(f"draft has another rule on this field: {_label(g)}")
        else:
            out["extra"].append(_label(g))
    ref_levels = {lvl for r in ref for lvl in r["levels"]}
    got_levels = {lvl for g in got for lvl in g["levels"]}
    out["levels"] = {"only_in_verified": sorted(ref_levels - got_levels),
                     "only_in_draft": sorted(got_levels - ref_levels)}
    return out


def other_differences(reference: dict, draft: dict) -> list[str]:
    lines = []
    for key in ("level", "mode"):
        if reference.get(key) != draft.get(key):
            lines.append(f"{key}: verified {reference.get(key)!r}, draft {draft.get(key)!r}")
    for key in ("level", "group", "benefit_type"):
        a, b = sorted(reference["categories"][key]), sorted(draft["categories"][key])
        if a != b:
            lines.append(f"categories.{key}: verified {a}, draft {b}")
    rd = {d["doc"]: d["use"] for d in reference["documents_required"]}
    dd = {d["doc"]: d["use"] for d in draft["documents_required"]}
    if rd != dd:
        lines.append(f"documents: verified {rd}, draft {dd}")
    rh, dh = reference["how_to_apply"], draft["how_to_apply"]
    for key in ("channel", "portal_url"):
        if rh.get(key) != dh.get(key):
            lines.append(f"how_to_apply.{key}: verified {rh.get(key)!r}, draft {dh.get(key)!r}")
    return lines


def _saved_sources(scheme_id: str) -> list[Path]:
    return [p for p in sorted(SOURCES_DIR.glob("*.txt"))
            if scheme_id in parse_source(p.read_text(encoding="utf-8")).schemes]


async def _run_tool(reference_id: str, eval_id: str, urls: list[str], model: str | None) -> dict:
    from app.config import get_settings
    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is not set (.env)")

    async def call(prompt: str) -> str:
        return await ds.call_gemini(prompt, settings.gemini_api_key, model or settings.gemini_model)

    with tempfile.TemporaryDirectory() as tmp:  # a copy: data/go_pdfs/ headers stay untouched
        for p in _saved_sources(reference_id):
            shutil.copy(p, tmp)
        return await ds.draft(eval_id, urls, call, sources_dir=Path(tmp), overwrite=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reference", default="pudhumai_penn", help="a verified scheme id in rules/")
    ap.add_argument("--id", default=None, help="draft id (default: <reference>_eval)")
    ap.add_argument("--draft", default=None, help="compare this existing draft file instead of running Gemini")
    ap.add_argument("--model", default=None)
    args = ap.parse_args(argv)
    eval_id = args.id or f"{args.reference}_eval"
    reference = load_file(RULES / f"{args.reference}.yaml").model_dump(mode="json")

    dropped, relabelled = None, None
    if args.draft:
        draft = yaml.safe_load(Path(args.draft).read_text(encoding="utf-8"))
    else:
        try:
            result = asyncio.run(_run_tool(args.reference, eval_id, reference["sources"], args.model))
        except ds.DraftError as e:
            print(f"\nTOOL STOPPED (nothing written): {e}")
            for p in e.problems:
                print(f"  - {p}")
            if e.data is None:
                return 1
            print("Comparing the checked conditions anyway (the tool would not have written this draft).")
            draft = e.data
            dropped = e.dropped
            relabelled, first = [], e.first_problems
        else:
            draft, dropped, relabelled = result["data"], result["dropped"], result["relabelled"]
            first = result["first_problems"]
            print(f"Draft written: {result['path'].relative_to(ROOT)} (Gemini calls: {result['calls']})")
        print(f"\nFIRST GEMINI ANSWER FAILED THE SCHEMA ON: {len(first)} point(s)")
        for p in first:
            print(f"  - {p}")

    c = compare(reference, draft)
    n_ref = len(_flat(reference))
    print(f"\nDRAFT EVAL: {eval_id} vs verified {args.reference} ({n_ref} conditions)")
    for key, title in (("matched", "MATCHED"), ("wrong", "EXTRA OR WRONG (same field)"), ("missed", "MISSED"),
                       ("extra", "EXTRA (field not in verified file)"), ("notes", "NOTES")):
        print(f"\n{title}: {len(c[key])}")
        for line in c[key]:
            print(f"  - {line}")
    print(f"\nSTUDENT LEVELS only in verified: {c['levels']['only_in_verified']}, "
          f"only in draft: {c['levels']['only_in_draft']}")
    if dropped is not None:
        print(f"\nQUOTES DROPPED BY THE CHECKER: {len(dropped)}")
        for line in dropped:
            print(f"  - {line}")
        print(f"\nTAMIL 'official' -> 'translated': {len(relabelled)}")
        for line in relabelled:
            print(f"  - {line}")
    others = other_differences(reference, draft)
    print(f"\nOTHER DIFFERENCES: {len(others)}")
    for line in others:
        print(f"  - {line}")
    print(f"\nSUMMARY: matched {len(c['matched'])}/{n_ref}, wrong {len(c['wrong'])}, missed {len(c['missed'])}, "
          f"extra {len(c['extra'])}" + (f", quotes dropped {len(dropped)}" if dropped is not None else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
