"""Retrieval + answer evaluation against a running Workbook instance.

Drives the platform only through its public HTTP API, exactly like a user would:
creates a knowledge base, uploads the corpus, waits for indexing, runs every gold
question through the search endpoint (and optionally through a real agent), and
writes a JSON result file used by the report.

    python run_eval.py --base http://localhost:8090 --label v2-hybrid --out results/v2-hybrid.json \
        --search '{"mode": "hybrid"}' --e2e

Run it against a throwaway stack: it creates an admin account on first use.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import string
import sys
import time
import unicodedata
from pathlib import Path

import httpx

HERE = Path(__file__).parent
CORPUS = HERE / "corpus"
GOLD = HERE / "gold.jsonl"
CREDS = HERE / ".eval-credentials.json"  # git-ignored

AGENT_INSTRUCTIONS = (
    "You are the internal assistant of Orbitra Systems. Answer ONLY from the provided knowledge passages. "
    "If the passages do not contain the answer, say you don't know. Reply in the language of the question. "
    "Keep answers short and include exact numbers, codes and names from the passages."
)

# ---------------------------------------------------------------- text normalisation for matching
_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = _AR_DIACRITICS.sub("", text)
    text = re.sub(r"[إأآٱ]", "ا", text).replace("ى", "ي").replace("ة", "ه")
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def contains(passage: str, needle: str) -> bool:
    return norm(needle) in norm(passage)


# ---------------------------------------------------------------- answer grading
_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
    "واحد": 1, "واحده": 1, "اثنين": 2, "اثنان": 2, "يومين": "2 يوم", "ثلاث": 3, "ثلاثه": 3, "تلات": 3, "تلاته": 3,
    "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5, "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثماني": 8, "ثمانيه": 8,
    "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10, "عشرين": 20, "ثلاثين": 30,
}
_UNITS = {"days": "day", "times": "time", "hours": "hour", "weeks": "week", "months": "month", "minutes": "minute",
          "ايام": "يوم", "يوما": "يوم", "ساعات": "ساعه", "مرات": "مره", "اسابيع": "اسبوع", "اشهر": "شهر", "شهور": "شهر"}


def grade_norm(text: str) -> str:
    text = norm(text).replace("**", " ").replace("-", " ").replace(",", "")
    words = []
    for w in re.findall(r"[\w.%]+", text):
        w = _UNITS.get(w, w)
        n = _NUMBER_WORDS.get(w)
        words.append(str(n) if n is not None else w)
    return " ".join(words)


_DECLINE = re.compile(
    r"don.?t know|do not know|not (?:in|found|available|mentioned|specified|covered|provided)|no (?:specific |such )?"
    r"(?:information|policy|mention|details?)|does not (?:have|mention|specify|include|cover)|doesn.?t (?:have|mention)|"
    r"لا اعرف|لا أعرف|معنديش|مش عارف|غير متوفر|غير موجود|غير مذكور|لا تتوفر|لا يتوفر|لا توجد|لا يوجد|ليس لدي|ليست لدي|"
    r"مش موجود|لم يرد|لم يذكر|لا تذكر|لا تحتوي|لا يحتوي|ليس هناك",
    re.IGNORECASE,
)


def grade(answer: str, q: dict) -> bool:
    """Lenient but fair: every answer keyword must appear (numbers/units normalised); unanswerable → declined."""
    if not q.get("answerable", True):
        return bool(_DECLINE.search(answer or ""))
    kws = q.get("answer_keywords") or []
    text = grade_norm(answer)
    return bool(kws) and all(grade_norm(k) in text for k in kws)


# ---------------------------------------------------------------- API client
class Client:
    def __init__(self, base: str) -> None:
        self.http = httpx.Client(base_url=base, timeout=httpx.Timeout(600, connect=10))
        self.token: str | None = None

    def _h(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def req(self, method: str, url: str, **kw):
        r = self.http.request(method, url, headers=self._h(), **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {url} -> {r.status_code}: {r.text[:400]}")
        return r.json() if r.content else None

    def login(self) -> None:
        if CREDS.exists():
            creds = json.loads(CREDS.read_text())
        else:
            alphabet = string.ascii_letters + string.digits
            creds = {"email": "eval@orbitra.example", "password": "".join(secrets.choice(alphabet) for _ in range(20)) + "#9"}
            CREDS.write_text(json.dumps(creds))
        if not self.req("GET", "/api/setup")["setup_done"]:
            out = self.req("POST", "/api/setup", json={"name": "Eval Runner", **creds})
        else:
            out = self.req("POST", "/api/auth/login", json=creds)
        self.token = out["access_token"]


def pick_models(c: Client) -> tuple[dict, dict]:
    models = c.req("GET", "/api/models")
    embed = next(m for m in models if m["type"] == "embedding")
    chat = next(m for m in models if m["type"] == "chat")
    return embed, chat


def ensure_kb(c: Client, label: str, kb_config: dict, embed_id: str, reuse: bool) -> tuple[dict, dict]:
    name = f"eval-{label}"  # label = knowledge base name; several runs can share one index
    existing = [kb for kb in c.req("GET", "/api/knowledge") if kb["name"] == name]
    if existing and reuse:
        kb = existing[0]
        docs = c.req("GET", f"/api/knowledge/{kb['id']}/documents")
        if docs and all(d["status"] == "ready" for d in docs):
            print(f"reusing {name}: {len(docs)} docs", flush=True)
            return kb, {"reused": True, "seconds": None, "documents": docs}
    for kb in existing:
        c.req("DELETE", f"/api/knowledge/{kb['id']}")
    kb = c.req("POST", "/api/knowledge", json={"name": name, "embedding_model_id": embed_id, **kb_config})
    files = sorted(p for p in CORPUS.iterdir() if p.is_file())
    started = time.perf_counter()
    payload = [("files", (p.name, p.read_bytes(), "application/octet-stream")) for p in files]
    c.req("POST", f"/api/knowledge/{kb['id']}/documents", files=payload)
    while True:
        docs = c.req("GET", f"/api/knowledge/{kb['id']}/documents")
        pending = [d for d in docs if d["status"] in {"queued", "processing"}]
        if not pending:
            break
        time.sleep(3)
    seconds = round(time.perf_counter() - started, 1)
    failed = [d for d in docs if d["status"] == "failed"]
    print(f"indexed {len(docs)} docs in {seconds}s, failed={[(d['filename'], d['error']) for d in failed]}", flush=True)
    return kb, {"reused": False, "seconds": seconds, "documents": docs}


# ---------------------------------------------------------------- retrieval evaluation
def rank_of(results: list[dict], needles: list[str]) -> int | None:
    for i, r in enumerate(results, start=1):
        text = r.get("content", "") + "\n" + (r.get("snippet") or "")
        if any(contains(text, n) for n in needles):
            return i
    return None


def search(c: Client, kb_id: str, q: dict, top_k: int, extra: dict, send_history: bool) -> tuple[dict, float]:
    body = {"query": q["question"], "top_k": top_k, **extra}
    if send_history and q.get("history"):
        body["history"] = q["history"]
    started = time.perf_counter()
    out = c.req("POST", f"/api/knowledge/{kb_id}/search", json=body)
    ms = (time.perf_counter() - started) * 1000
    if isinstance(out, list):  # v1 API returned a bare list
        out = {"results": out, "rewritten_query": None}
    return out, ms


def evaluate_retrieval(c: Client, kb_id: str, gold: list[dict], top_k: int, extra: dict, send_history: bool) -> list[dict]:
    rows = []
    for q in gold:
        out, ms = search(c, kb_id, q, top_k, extra, send_history)
        results = out["results"]
        row = {
            "id": q["id"],
            "category": q["category"],
            "question": q["question"],
            "answerable": q.get("answerable", True),
            "latency_ms": round(ms),
            "rewritten_query": out.get("rewritten_query"),
            "context_chars": sum(len(r.get("content", "")) for r in results[:5]),
            "results": [
                {
                    "filename": r.get("filename"),
                    "chunk_index": r.get("chunk_index"),
                    "score": r.get("score"),
                    "section": r.get("section"),
                    "content": (r.get("content") or "")[:1200],
                    "snippet": (r.get("snippet") or "")[:400] or None,
                    "matched_by": r.get("matched_by"),
                }
                for r in results
            ],
        }
        if row["answerable"]:
            row["rank"] = rank_of(results, q.get("evidence_any") or [])
            if q.get("evidence_all"):
                found = [any(contains(r.get("content", ""), n) for r in results[:5]) for n in q["evidence_all"]]
                row["all_found@5"] = all(found)
                row["all_coverage@5"] = sum(found) / len(found)
        else:
            row["rejected"] = len(results) == 0
        rows.append(row)
        status = row.get("rank") if row["answerable"] else ("rejected" if row["rejected"] else "returned")
        print(f"  {q['id']:<5} {q['category']:<18} rank={status} {ms:.0f}ms", flush=True)
    return rows


def summarize(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["answerable"]]
    neg = [r for r in rows if not r["answerable"]]

    def hit(rs, k):
        return round(sum(1 for r in rs if r.get("rank") and r["rank"] <= k) / max(len(rs), 1), 4)

    def mrr(rs):
        return round(sum(1 / r["rank"] for r in rs if r.get("rank") and r["rank"] <= 10) / max(len(rs), 1), 4)

    by_cat: dict[str, dict] = {}
    for cat in sorted({r["category"] for r in ans}):
        rs = [r for r in ans if r["category"] == cat]
        by_cat[cat] = {"n": len(rs), "hit@1": hit(rs, 1), "hit@3": hit(rs, 3), "hit@5": hit(rs, 5), "mrr": mrr(rs)}
    multi = [r for r in ans if "all_found@5" in r]
    lat = sorted(r["latency_ms"] for r in rows)
    return {
        "n_answerable": len(ans),
        "n_unanswerable": len(neg),
        "hit@1": hit(ans, 1),
        "hit@3": hit(ans, 3),
        "hit@5": hit(ans, 5),
        "hit@10": hit(ans, 10),
        "mrr@10": mrr(ans),
        "multi_hop_all@5": round(sum(r["all_found@5"] for r in multi) / max(len(multi), 1), 4) if multi else None,
        "unanswerable_rejected": round(sum(r["rejected"] for r in neg) / max(len(neg), 1), 4) if neg else None,
        "latency_p50_ms": lat[len(lat) // 2] if lat else None,
        "latency_p95_ms": lat[int(len(lat) * 0.95) - 1] if lat else None,
        "avg_context_chars@5": round(sum(r["context_chars"] for r in rows) / max(len(rows), 1)),
        "by_category": by_cat,
    }


# ---------------------------------------------------------------- end-to-end answers through a real agent
def evaluate_answers(c: Client, kb_id: str, chat_id: str, gold: list[dict], label: str, agent_cfg: dict) -> list[dict]:
    for a in c.req("GET", "/api/agents"):
        if a["name"] == f"eval-{label}":
            c.req("DELETE", f"/api/agents/{a['id']}")
    agent = c.req(
        "POST",
        "/api/agents",
        json={
            "name": f"eval-{label}",
            "instructions": AGENT_INSTRUCTIONS,
            "model_id": chat_id,
            "temperature": 0.1,
            "top_k": 5,
            "knowledge_base_ids": [kb_id],
        },
    )
    if agent_cfg:
        agent = c.req("PATCH", f"/api/agents/{agent['id']}", json=agent_cfg)
    key = c.req("POST", f"/api/agents/{agent['id']}/keys", json={"name": "eval"})["key"]
    api = httpx.Client(base_url=str(c.http.base_url), timeout=httpx.Timeout(900, connect=10),
                       headers={"Authorization": f"Bearer {key}"})
    rows = []
    for q in gold:
        messages = list(q.get("history") or []) + [{"role": "user", "content": q["question"]}]
        for attempt in (1, 2):  # an infrastructure error (502, timeout) gets one more try
            started = time.perf_counter()
            try:
                r = api.post("/v1/chat/completions", json={"model": "agent", "messages": messages})
                r.raise_for_status()
                body = r.json()
                answer = body["choices"][0]["message"]["content"]
                cites = [x.get("filename") for x in body.get("citations", [])]
                error = None
                break
            except Exception as exc:  # noqa: BLE001 - recorded in the report
                answer, cites, error = "", [], f"attempt {attempt}: {str(exc)[:300]}"
                time.sleep(20)
        seconds = round(time.perf_counter() - started, 1)
        correct = grade(answer, q)
        rows.append({"id": q["id"], "answer": answer, "citations": cites, "seconds": seconds,
                     "correct": correct, "error": error})
        print(f"  {q['id']:<5} correct={correct} {seconds}s", flush=True)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8090")
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--kb", default="{}", help="knowledge base config JSON (chunk_size, chunk_overlap, …)")
    ap.add_argument("--search", default="{}", help="extra search parameters JSON")
    ap.add_argument("--agent", default="{}", help="agent PATCH JSON applied before the answer test")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--send-history", action="store_true")
    ap.add_argument("--reuse", action="store_true", help="reuse an already indexed knowledge base")
    ap.add_argument("--kb-name", default="", help="knowledge base to (re)use; defaults to the label")
    ap.add_argument("--e2e", action="store_true", help="also ask every question through a real agent")
    ap.add_argument("--only", default="", help="comma-separated question ids")
    ap.add_argument(
        "--e2e-per-category", type=int, default=0, help="answer test on the first N questions of each category (0 = all)"
    )
    args = ap.parse_args()

    gold = [json.loads(line) for line in GOLD.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.only:
        keep = set(args.only.split(","))
        gold = [q for q in gold if q["id"] in keep]
    c = Client(args.base)
    c.login()
    embed, chat = pick_models(c)
    kb, ingest = ensure_kb(c, args.kb_name or args.label, json.loads(args.kb), embed["id"], args.reuse)
    kb = c.req("GET", f"/api/knowledge/{kb['id']}")
    print(f"searching {len(gold)} questions…", flush=True)
    rows = evaluate_retrieval(c, kb["id"], gold, args.top_k, json.loads(args.search), args.send_history)
    result = {
        "label": args.label,
        "embedding_model": embed["name"],
        "chat_model": chat["name"],
        "kb": {k: kb.get(k) for k in ("chunk_size", "chunk_overlap", "chunk_count", "document_count", "embedding_dimensions")},
        "ingest": {"seconds": ingest["seconds"], "documents": [
            {k: d.get(k) for k in ("filename", "status", "chunk_count", "error")} for d in ingest["documents"]]},
        "search_params": json.loads(args.search),
        "summary": summarize(rows),
        "rows": rows,
    }
    write(result, args.out)  # retrieval results are kept even if the (slow) answer test is interrupted
    if args.e2e:
        print("asking the agent…", flush=True)
        e2e_gold = gold
        if args.e2e_per_category:
            seen: dict[str, int] = {}
            e2e_gold = []
            for q in gold:
                if seen.get(q["category"], 0) < args.e2e_per_category:
                    seen[q["category"]] = seen.get(q["category"], 0) + 1
                    e2e_gold.append(q)
        answers = evaluate_answers(c, kb["id"], chat["id"], e2e_gold, args.label, json.loads(args.agent))
        result["answers"] = answers
        result["summary"]["n_answered"] = len(answers)
        ans = [a for a, q in zip(answers, e2e_gold) if q.get("answerable", True)]
        neg = [a for a, q in zip(answers, e2e_gold) if not q.get("answerable", True)]
        result["summary"]["answer_accuracy"] = round(sum(a["correct"] for a in ans) / max(len(ans), 1), 4)
        result["summary"]["unanswerable_declined"] = round(sum(a["correct"] for a in neg) / max(len(neg), 1), 4) if neg else None
        secs = sorted(a["seconds"] for a in answers)
        result["summary"]["answer_seconds_p50"] = secs[len(secs) // 2]
    write(result, args.out)
    s = result["summary"]
    print(json.dumps({k: v for k, v in s.items() if k != "by_category"}, indent=2))


def write(result: dict, path: str) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    s = result["summary"]
    print(json.dumps({k: v for k, v in s.items() if k != "by_category"}, indent=2))


if __name__ == "__main__":
    sys.exit(main())
