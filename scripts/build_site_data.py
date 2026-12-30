"""Turn the saved results into the one file the site reads."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data import CORE, read_rows, review_test
from src.judge import QUESTION
from src.pipeline import listed
from src.predict import fit_predict

DATA = ROOT / "data/processed"


def main() -> None:
    reading = {x["key"]: x["reading"] for name in ("past", "new") for x in read_rows(DATA / f"readings_{name}.jsonl.gz")}
    rows = [{**row, "reading": reading[row["key"]]} for row in read_rows(DATA / "reports.jsonl.gz")]
    past, new = ([row for row in rows if row["split"] == name] for name in ("past", "new"))
    source = {row["key"]: row for row in review_test(rows)}
    builder, fresh = ({(x["key"], x["field"]): x for x in json.loads((DATA / f"{name}_reading.json").read_text())["claims"]} for name in ("second", "fresh"))
    flags = [{"question": QUESTION[f["field"]], "company": source[f["key"]]["entity"], "report_id": source[f["key"]]["report_id"],
              "submitted": source[f["key"]]["submitted"], "story": source[f["key"]]["narrative"], "builder_reading": builder[f["key"], f["field"]]["label"],
              "fresh_reading": fresh[f["key"], f["field"]]["label"], "fresh_reason": fresh[f["key"], f["field"]]["reason"],
              **{k: f[k] for k in ("filed", "should_be", "quote", "why", "defence", "score")}}
             for f in listed(json.loads((DATA / "review_tool.json").read_text()))]
    # One report per company, then more in file order.
    first = list({row["entity"]: row for row in reversed(new)}.values())
    shown = (first + [row for row in new if row not in first])[:20]
    expected = {field: fit_predict(past, shown, field) for field in CORE}
    examples = [{"report_id": row["report_id"], "company": row["entity"], "submitted": row["submitted"], "story": row["narrative"],
                 "fields": [{"question": QUESTION[f], "filed": row["filed"][f], "expected": expected[f][0][i], "sure": round(expected[f][1][i], 2),
                             "read": row["reading"][f]["answer"], "quote": row["reading"][f]["quote"]} for f in CORE]}
                for i, row in enumerate(shown)]
    metrics = json.loads((DATA / "metrics.json").read_text())
    (ROOT / "site/data/site.json").write_text(json.dumps({"metrics": {"filing_match": {"methods": metrics["filing_match"]["methods"]}}, "flags": flags, "examples": examples}, indent=1, ensure_ascii=False) + "\n")
    print(f"flags={len(flags)} examples={len(examples)}")


if __name__ == "__main__":
    main()
