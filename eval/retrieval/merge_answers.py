"""Replace answers that failed for infrastructure reasons with those of a re-run (same question ids).

    python merge_answers.py results/v1-baseline.json results/v1-retry.json
"""

import json
import sys
from pathlib import Path

main_path, retry_path = Path(sys.argv[1]), Path(sys.argv[2])
main, retry = json.loads(main_path.read_text(encoding="utf-8")), json.loads(retry_path.read_text(encoding="utf-8"))
fresh = {a["id"]: a for a in retry.get("answers", [])}
replaced = []
for i, a in enumerate(main["answers"]):
    if a.get("error") and a["id"] in fresh:
        main["answers"][i] = dict(fresh[a["id"]], retried=True)
        replaced.append(a["id"])
gold = {json.loads(x)["id"]: json.loads(x) for x in Path("gold.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()}
ans = [a for a in main["answers"] if gold[a["id"]].get("answerable", True)]
neg = [a for a in main["answers"] if not gold[a["id"]].get("answerable", True)]
main["summary"]["answer_accuracy"] = round(sum(a["correct"] for a in ans) / max(len(ans), 1), 4)
main["summary"]["unanswerable_declined"] = round(sum(a["correct"] for a in neg) / max(len(neg), 1), 4) if neg else None
main_path.write_text(json.dumps(main, ensure_ascii=False, indent=2), encoding="utf-8")
print("replaced", replaced, "accuracy", main["summary"]["answer_accuracy"])
