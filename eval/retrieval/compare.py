"""Print a per-question comparison of two or more result files (for tuning and review).

    python compare.py results/v1-baseline.json results/v2-hybrid.json [--only-changed]
"""

import json
import sys
from pathlib import Path


def main() -> None:
    files = [a for a in sys.argv[1:] if not a.startswith("--")]
    only_changed = "--only-changed" in sys.argv
    runs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]
    print("id    category            " + "  ".join(f"{r['label'][:12]:>12}" for r in runs))
    for i, row in enumerate(runs[0]["rows"]):
        cells = []
        for r in runs:
            x = r["rows"][i]
            if x["answerable"]:
                top = x["results"][0]["score"] if x["results"] else None
                cells.append(f"{('#' + str(x['rank'])) if x['rank'] else 'miss':>5} {top if top is None else round(top, 2)!s:>6}")
            else:
                top = x["results"][0]["score"] if x["results"] else None
                cells.append(f"{'rej' if x['rejected'] else 'ret':>5} {top if top is None else round(top, 2)!s:>6}")
        if only_changed and len({c.split()[0] for c in cells}) == 1:
            continue
        print(f"{row['id']:<5} {row['category']:<18} " + "  ".join(f"{c:>12}" for c in cells))
    for r in runs:
        s = r["summary"]
        print(r["label"], {k: s[k] for k in ("hit@1", "hit@3", "hit@5", "mrr@10", "unanswerable_rejected") if k in s})


if __name__ == "__main__":
    main()
