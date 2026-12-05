"""Name-matcher accuracy on labelled FAKE name pairs (eval/name_pairs.json).

Run from the project root:  python eval/run_match_eval.py   (or: python -m eval.run_match_eval)

Prints:
- accuracy: how often our status (match / check / mismatch) equals the label
- mismatch recall: of the pairs that really are different people, how many we flagged as "mismatch"
  (and how many we at least warned about with "check", so the user still looks at them)
- missed mismatches: different-people pairs we marked "match" (pass), the worst error: nobody looks again
- false alarms: same-person pairs we marked "mismatch" (fail), which would scare a user for nothing
"""
import sys
from pathlib import Path

# Let `python eval/<script>.py` find the `app` package: add the project root to the path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
from collections import Counter

from app.matching.tamil_name import compare_names

PAIRS_FILE = Path(__file__).resolve().parent / "name_pairs.json"
STATUSES = ("match", "check", "mismatch")


def run(pairs_file: Path = PAIRS_FILE) -> dict:
    pairs = json.loads(pairs_file.read_text(encoding="utf-8"))
    confusion = Counter()  # (label, predicted) -> count
    misses = []
    for p in pairs:
        m = compare_names(p["a"], p["b"])
        confusion[(p["label"], m.status)] += 1
        if m.status != p["label"]:
            misses.append((p["a"], p["b"], p["label"], m))

    right = sum(confusion[(s, s)] for s in STATUSES)
    real_mismatch = sum(confusion[("mismatch", s)] for s in STATUSES)
    caught = confusion[("mismatch", "mismatch")]
    warned = confusion[("mismatch", "check")]
    missed = confusion[("mismatch", "match")]       # label mismatch, we said pass
    false_alarms = confusion[("match", "mismatch")]  # label match (same person), we said fail
    pct = lambda r, t: f"{100 * r / t:5.1f}%" if t else "  n/a"  # noqa: E731

    print(f"\nName pairs: {len(pairs)}   ({', '.join(f'{s}: {sum(confusion[(s, x)] for x in STATUSES)}' for s in STATUSES)})")
    print("\nConfusion (rows = label, columns = our answer):")
    print(f"  {'':10}" + "".join(f"{s:>10}" for s in STATUSES))
    for label in STATUSES:
        print(f"  {label:10}" + "".join(f"{confusion[(label, s)]:>10}" for s in STATUSES))
    print(f"\nACCURACY:                     {pct(right, len(pairs))}  ({right}/{len(pairs)})")
    print(f"MISMATCH RECALL (fail):       {pct(caught, real_mismatch)}  ({caught}/{real_mismatch})")
    print(f"Mismatches caught or warned:  {pct(caught + warned, real_mismatch)}  ({caught + warned}/{real_mismatch})")
    print(f"Missed mismatches (marked pass): {missed}")
    print(f"False alarms (fail on same person): {false_alarms}")
    if misses:
        print("\nDisagreements (fake names only):")
        for a, b, label, m in misses:
            print(f"  {a!r:24} vs {b!r:22} label {label:8} got {m.status:8} score {m.score:3}  {m.reason}")
    return {"accuracy": right / len(pairs), "mismatch_recall": caught / real_mismatch if real_mismatch else None,
            "caught_or_warned": (caught + warned) / real_mismatch if real_mismatch else None,
            "missed_mismatches": missed, "false_alarms": false_alarms, "misses": misses}


if __name__ == "__main__":
    result = run()
    sys.exit(0 if result["accuracy"] > 0 else 1)
