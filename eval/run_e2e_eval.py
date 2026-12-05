"""End-to-end eval: fake document photos -> agent graph (Run A + Run B) -> final report status.

Run from the project root:  python eval/run_e2e_eval.py   (or: python -m eval.run_e2e_eval)
Uses only the FAKE documents in eval/test_cases/ (made by eval/generate_fakes.py). Cloud OCR and Gemini are
switched off, so nothing leaves the laptop and the explanation is the static text.

Document sets (14):
  same_pN     the 4 documents of one fake person (6 sets)
  mixed_pN    person N's Aadhaar + the other 3 documents of person N+1: a REAL name + DOB mismatch (6 sets)
  missing_*   one person with one document left out (2 sets)
Each set uses the scheme that fits the community on its (true) community certificate, and the same answers
to the page questions (UG, 3-year degree, Government college, Government school, not first graduate).

How each set is scored:
  expected status = Run B on the TRUE values from answers.json (what a careful user would confirm)
  measured status = Run A on the photos, the user confirms what we read WITHOUT fixing anything (worst case),
                    then Run B
  correct final status %  = measured == expected
  missed mismatches       = in a mixed set, a name / DOB / gender check between documents of DIFFERENT people
                            that came out ✅ pass (nobody would look at it again). Must be 0.
  time per check          = Run A time of the set's photos + Run B time (each photo is read once and reused)
"""
import sys
from pathlib import Path

# Let `python eval/<script>.py` find the `app` and `eval` packages: add the project root to the path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import os

# Fail closed: no cloud OCR, no Gemini in the eval (env vars win over .env).
os.environ.update({"ENABLE_CLOUD_OCR": "false", "MISTRAL_API_KEY": "", "GEMINI_API_KEY": ""})

import asyncio
import json
import time

from app.agent import graph
from eval.generate_fakes import OUT_DIR, generate

DOC_ORDER = ("aadhaar", "community", "income", "marksheet")
SCHEME_FOR = {"BC": "bc_mbc_dnc_postmatric", "MBC": "bc_mbc_dnc_postmatric", "DNC": "bc_mbc_dnc_postmatric",
              "SC": "sc_st_postmatric", "ST": "sc_st_postmatric", "OC": "pudhumai_penn"}
ANSWERS = {"course_level": "ug", "ug_course": "degree_3yr", "college_type": "government",
           "govt_school_6_12": "government", "first_graduate": "no"}
CROSS_CHECKS = ("name", "dob", "gender")  # item codes that compare two documents


def files_by_person(answers: dict) -> dict[str, dict[str, str]]:
    """{"p1": {"aadhaar": "p1_aadhaar_....jpg", ...}, ...}"""
    out: dict[str, dict[str, str]] = {}
    for fname, ans in answers.items():
        out.setdefault(fname.split("_")[0], {})[ans["doc_type"]] = fname
    return dict(sorted(out.items(), key=lambda kv: int(kv[0][1:])))


def make_sets(people: dict[str, dict[str, str]]) -> list[dict]:
    ids = list(people)
    sets = [{"name": f"same_{p}", "files": [people[p][t] for t in DOC_ORDER], "mixed": False} for p in ids]
    for i, p in enumerate(ids):
        q = ids[(i + 1) % len(ids)]
        sets.append({"name": f"mixed_{p}_{q}", "mixed": True,
                     "files": [people[p]["aadhaar"]] + [people[q][t] for t in DOC_ORDER[1:]]})
    sets.append({"name": f"missing_income_{ids[0]}", "mixed": False,
                 "files": [people[ids[0]][t] for t in DOC_ORDER if t != "income"]})
    sets.append({"name": f"missing_marksheet_{ids[3]}", "mixed": False,
                 "files": [people[ids[3]][t] for t in DOC_ORDER if t != "marksheet"]})
    return sets


def scheme_for(files: list[str], answers: dict) -> str:
    community = next(answers[f]["fields"]["community"] for f in files if answers[f]["doc_type"] == "community")
    return SCHEME_FOR[community]


async def run_b(documents: list[dict], scheme: str) -> tuple[dict, list[dict], float]:
    """Run B; returns (report, all document check items incl. passes, seconds)."""
    start = time.perf_counter()
    state = await graph.CHECK_GRAPH.ainvoke({"documents": documents, "scheme_id": scheme, "answers": ANSWERS,
                                             "want_explanation": True, "today": None})
    return state["report"], state["doc_items"], time.perf_counter() - start


def missed(doc_items: list[dict], owners: list[str]) -> list[str]:
    """Cross-document checks that PASSED although the two documents belong to different people."""
    return [it["code"] for it in doc_items
            if it["status"] == "pass" and it["code"].split("_")[0] in CROSS_CHECKS and len(it["idx"]) == 2
            and owners[it["idx"][0]] != owners[it["idx"][1]]]


async def run(cases_dir: Path = OUT_DIR) -> dict:
    answers_file = cases_dir / "answers.json"
    if not answers_file.exists():
        generate(cases_dir)
    answers = json.loads(answers_file.read_text(encoding="utf-8"))
    sets = make_sets(files_by_person(answers))

    # Run A once per photo (the mixed sets reuse the same photos).
    read: dict[str, tuple[dict, float]] = {}
    for fname in sorted({f for s in sets for f in s["files"]}):
        start = time.perf_counter()
        result = await graph.run_upload((cases_dir / fname).read_bytes())
        read[fname] = (result, time.perf_counter() - start)

    rows, times, right, missed_total, expected_missed = [], [], 0, 0, 0
    for s in sets:
        scheme = scheme_for(s["files"], answers)
        owners = [f.split("_")[0] for f in s["files"]]
        truth_docs = [{"doc_type": answers[f]["doc_type"], "fields": answers[f]["fields"]} for f in s["files"]]
        expected, truth_items, _ = await run_b(truth_docs, scheme)

        # What the browser would send: only photos that gave a form (not retake / unknown), as read.
        kept = [f for f in s["files"] if not read[f][0]["retake"] and read[f][0]["doc_type"] != "unknown"]
        docs = [{"doc_type": read[f][0]["doc_type"],
                 "fields": {k: v["value"] for k, v in read[f][0]["fields"].items()}} for f in kept]
        got, got_items, b_time = await run_b(docs, scheme)
        seconds = sum(read[f][1] for f in s["files"]) + b_time
        times.append(seconds)

        miss = missed(got_items, [f.split("_")[0] for f in kept]) if s["mixed"] else []
        missed_total += len(miss)
        expected_missed += len(missed(truth_items, owners)) if s["mixed"] else 0
        ok = got["status"] == expected["status"]
        right += ok
        rows.append((s["name"], scheme, expected["status"], got["status"], expected["score"], got["score"], ok, miss,
                     seconds, len(s["files"]) - len(kept)))

    n = len(sets)
    print(f"\nDocument sets: {n}   photos read: {len(read)}")
    print(f"\n  {'set':<22} {'scheme':<22} {'expected':<13} {'got':<13} {'score exp/got':<14} time")
    for name, scheme, exp, got, es, gs, ok, miss, sec, dropped in rows:
        flag = "" if ok else "  <-- status differs"
        extra = (f"  dropped {dropped} photo(s)" if dropped else "") + (f"  MISSED {miss}" if miss else "")
        print(f"  {name:<22} {scheme:<22} {exp:<13} {got:<13} {es:>3} / {gs:<8} {sec:5.2f}s{flag}{extra}")
    a_times = [t for _, t in read.values()]
    print(f"\nCORRECT FINAL STATUS:      {100 * right / n:5.1f}%  ({right}/{n})")
    print(f"AVERAGE TIME PER CHECK:    {sum(times) / n:.2f}s  "
          f"(Run A {sum(a_times) / len(a_times):.2f}s per photo, local Tesseract; Run B incl. static explanation)")
    print(f"MISSED MISMATCHES:         {missed_total}  (must be 0; on the true values: {expected_missed})")
    return {"status_accuracy": right / n, "avg_seconds": sum(times) / n, "missed_mismatches": missed_total,
            "expected_missed": expected_missed, "rows": rows}


if __name__ == "__main__":
    result = asyncio.run(run())
    sys.exit(0 if result["missed_mismatches"] == 0 and result["expected_missed"] == 0 else 1)
