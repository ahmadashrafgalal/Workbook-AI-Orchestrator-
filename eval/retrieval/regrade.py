"""Re-grade stored answers with the current `grade()` (same rule for every result file)."""

import json
import sys
from pathlib import Path

from run_eval import grade

gold = {json.loads(x)["id"]: json.loads(x) for x in Path("gold.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
for path in sys.argv[1:]:
    p = Path(path)
    r = json.loads(p.read_text(encoding="utf-8"))
    changed = []
    for a in r.get("answers", []):
        new = grade(a["answer"], gold[a["id"]])
        if new != a["correct"]:
            changed.append((a["id"], a["correct"], new))
        a["correct"] = new
    ans = [a for a in r["answers"] if gold[a["id"]].get("answerable", True)]
    neg = [a for a in r["answers"] if not gold[a["id"]].get("answerable", True)]
    r["summary"]["answer_accuracy"] = round(sum(a["correct"] for a in ans) / max(len(ans), 1), 4)
    r["summary"]["unanswerable_declined"] = round(sum(a["correct"] for a in neg) / max(len(neg), 1), 4) if neg else None
    p.write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf-8")
    print(p.name, r["summary"]["answer_accuracy"], r["summary"]["unanswerable_declined"], "changed:", changed)
