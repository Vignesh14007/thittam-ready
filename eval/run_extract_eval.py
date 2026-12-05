"""Field-extraction accuracy on the FAKE test documents (local Tesseract only, no cloud).

Run from the project root:  python eval/run_extract_eval.py   (or: python -m eval.run_extract_eval)
Makes the fake documents first if eval/test_cases/answers.json is missing.
"""
import sys
from pathlib import Path

# Let `python eval/<script>.py` find the `app` and `eval` packages: add the project root to the path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import re
import time
import unicodedata
from collections import defaultdict

from app.extract.pipeline import read_document
from eval.generate_fakes import OUT_DIR, generate


def same(expected, got) -> bool:
    """Exact for numbers/dates; for text ignore case, extra spaces, dots and zero-width joiners."""
    if isinstance(expected, str) and isinstance(got, str):
        def norm(s):
            s = unicodedata.normalize("NFC", s).translate({0x200C: None, 0x200D: None}).replace(".", " ")
            return re.sub(r"\s+", " ", s).strip().casefold()
        return norm(expected) == norm(got)
    return expected == got


def run(cases_dir: Path = OUT_DIR) -> dict:
    answers_file = cases_dir / "answers.json"
    if not answers_file.exists():
        generate(cases_dir)
    answers = json.loads(answers_file.read_text(encoding="utf-8"))

    by_field = defaultdict(lambda: [0, 0])  # "income.annual_income" -> [right, total]
    by_group = defaultdict(lambda: [0, 0])  # "ta", "blurred", ... -> [right, total]
    type_right, misses = 0, []
    start = time.time()
    for fname, ans in answers.items():
        doc = read_document((cases_dir / fname).read_bytes())
        type_right += doc.doc_type == ans["doc_type"]
        for name, expected in ans["fields"].items():
            got = doc.fields.get(name, {}).get("value")
            ok = same(expected, got)
            for key, table in ((f"{ans['doc_type']}.{name}", by_field), (ans["lang"], by_group),
                               (ans["variant"], by_group)):
                table[key][0] += ok
                table[key][1] += 1
            if not ok:
                misses.append((fname, name, expected, got))

    right = sum(r for r, _ in by_field.values())
    total = sum(t for _, t in by_field.values())
    pct = lambda r, t: f"{100 * r / t:5.1f}%"  # noqa: E731
    print(f"\nDocuments: {len(answers)}   time: {time.time() - start:.1f}s")
    print(f"Document type accuracy: {pct(type_right, len(answers))}  ({type_right}/{len(answers)})")
    print("\nField accuracy by field:")
    for key in sorted(by_field):
        r, t = by_field[key]
        print(f"  {key:<26} {pct(r, t)}  ({r}/{t})")
    print("\nField accuracy by language / photo quality:")
    for key in sorted(by_group):
        r, t = by_group[key]
        print(f"  {key:<26} {pct(r, t)}  ({r}/{t})")
    print(f"\nOVERALL FIELD ACCURACY: {pct(right, total)}  ({right}/{total})")
    if misses:
        print("\nMisses (fake data only):")
        for fname, name, expected, got in misses:
            print(f"  {fname:<30} {name:<14} expected {expected!r}  got {got!r}")
    return {"field_accuracy": right / total, "doc_type_accuracy": type_right / len(answers), "misses": misses}


if __name__ == "__main__":
    result = run()
    sys.exit(0 if result["field_accuracy"] > 0 else 1)
