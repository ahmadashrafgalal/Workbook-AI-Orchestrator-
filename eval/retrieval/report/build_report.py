"""Build the Arabic evaluation report (HTML with embedded fonts → PDF through headless Edge).

    python report/build_report.py results/v1-baseline.json results/v2-semantic.json ... --out ../../docs/...pdf

The first result file is treated as the baseline and the last as the final system.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONTS = ROOT.parents[1] / "web" / "node_modules"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")

sys.path.insert(0, str(ROOT))
from run_eval import contains, norm  # noqa: E402

CATEGORY_AR = {
    "fact_ar": "حقيقة مباشرة (عربي)",
    "fact_en": "حقيقة مباشرة (إنجليزي)",
    "dialect_eg": "عامية مصرية",
    "cross_lingual": "بين لغتين",
    "code_lookup": "أكواد وأرقام",
    "article_lookup": "رقم مادة",
    "json_rule_semantic": "قاعدة JSON بالمعنى",
    "penalty_ladder": "سلّم الجزاءات",
    "distractor": "مُشتِّت (أرقام متشابهة)",
    "multi_hop": "أكثر من مصدر",
    "table_csv": "جدول CSV",
    "follow_up": "سؤال متابعة",
    "repealed_amended": "مادة مُعدّلة/ملغاة",
    "unanswerable": "لا إجابة له",
}
SOURCE_AR = {"semantic": "المعنى", "keyword": "الكلمات", "reference": "رقم المادة", "amendment": "تعديل"}


def esc(x: object) -> str:
    return html.escape(str(x if x is not None else ""))


def font_face(family: str, path: Path, weight: str) -> str:
    data = base64.b64encode(path.read_bytes()).decode()
    return (
        f"@font-face{{font-family:'{family}';src:url('data:font/woff2;base64,{data}') format('woff2');"
        f"font-weight:{weight};}}"
    )


def fonts_css() -> str:
    plex = FONTS / "@fontsource" / "ibm-plex-sans-arabic" / "files"
    out = [font_face("Plex Arabic", plex / f"ibm-plex-sans-arabic-arabic-{w}-normal.woff2", w) for w in ("400", "600", "700")]
    out.append(font_face("Inter", FONTS / "@fontsource-variable/inter/files/inter-latin-wght-normal.woff2", "100 900"))
    out.append(
        font_face("JB Mono", FONTS / "@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2", "100 800")
    )
    return "\n".join(out)


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.0f}%"


def highlight(text: str, needles: list[str]) -> str:
    """Escape text and <mark> the evidence strings (matched after Arabic/whitespace normalisation)."""
    out = esc(text.replace("**", ""))
    for n in needles or []:
        # Build a tolerant regex over the escaped text: any whitespace run, optional diacritics/tatweel.
        parts = [re.escape(esc(ch)) for ch in n.strip() if not ch.isspace()]
        if not parts:
            continue
        pattern = r"[\s\u064b-\u065f\u0640*]*".join(parts)
        out = re.sub(pattern, lambda m: f"<mark>{m.group(0)}</mark>", out, count=1)
    return out


def rank_chip(row: dict) -> str:
    if not row.get("answerable", True):
        ok = row.get("rejected")
        return f'<span class="chip {"ok" if ok else "warn"}">{"رُفض ✓" if ok else "أعاد نتائج"}</span>'
    r = row.get("rank")
    if r is None:
        return '<span class="chip bad">لم يُوجد</span>'
    cls = "ok" if r == 1 else ("mid" if r <= 3 else "warn")
    return f'<span class="chip {cls}">#{r}</span>'


def bar(value: float | None, best: float) -> str:
    if value is None:
        return "—"
    w = 0 if best <= 0 else max(2, value / best * 100)
    return f'<div class="bar"><span style="width:{w:.0f}%"></span><b>{pct(value)}</b></div>'


# ---------------------------------------------------------------- sections
def summary_table(runs: list[dict]) -> str:
    keys = [
        ("hit@1", "أول نتيجة صحيحة (Hit@1)"),
        ("hit@3", "ضمن أول 3 (Hit@3)"),
        ("hit@5", "ضمن أول 5 (Hit@5)"),
        ("mrr@10", "MRR@10"),
        ("multi_hop_all@5", "كل أدلة السؤال المركّب ضمن 5"),
        ("unanswerable_rejected", "رفض الأسئلة التي لا إجابة لها"),
        ("answer_accuracy", "دقة الإجابة النهائية من الموديل"),
        ("unanswerable_declined", "الموديل قال «لا أعرف» عند عدم وجود إجابة"),
    ]
    head = "".join(f"<th>{esc(r['title'])}</th>" for r in runs)
    rows = []
    for k, label in keys:
        vals = [r["summary"].get(k) for r in runs]
        best = max((v for v in vals if v is not None), default=0)
        cells = []
        for v in vals:
            if k == "mrr@10":
                cells.append(f"<td class='num'>{'—' if v is None else f'{v:.3f}'}</td>")
            else:
                cells.append(f"<td>{bar(v, 1.0) if v is not None else '—'}</td>")
            _ = best
        rows.append(f"<tr><th class='rowh'>{label}</th>{''.join(cells)}</tr>")
    lat = "".join(f"<td class='num'>{r['summary'].get('latency_p50_ms', '—')} ms</td>" for r in runs)
    ctx = "".join(f"<td class='num'>{r['summary'].get('avg_context_chars@5', '—'):,}</td>" for r in runs)
    rows.append(f"<tr><th class='rowh'>زمن البحث (الوسيط)</th>{lat}</tr>")
    rows.append(f"<tr><th class='rowh'>حجم السياق لأول 5 نتائج (حرف)</th>{ctx}</tr>")
    return f"<table class='grid'><thead><tr><th></th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def category_table(runs: list[dict]) -> str:
    cats = list(runs[-1]["summary"]["by_category"])
    head = "".join(f"<th>{esc(r['title'])}</th>" for r in runs)
    rows = []
    for cat in cats:
        n = runs[-1]["summary"]["by_category"][cat]["n"]
        cells = []
        for r in runs:
            c = r["summary"]["by_category"].get(cat)
            cells.append(f"<td>{bar(c['hit@3'], 1.0) if c else '—'}</td>")
        rows.append(f"<tr><th class='rowh'>{esc(CATEGORY_AR.get(cat, cat))} <span class='n'>({n})</span></th>{''.join(cells)}</tr>")
    return (
        "<table class='grid'><thead><tr><th>الفئة — Hit@3</th>"
        f"{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
    )


def passage_html(res: dict, needles: list[str], n: int) -> str:
    where = esc(res.get("filename"))
    if res.get("section"):
        where += f" <span class='sec'>› {esc(res['section'].split(' › ')[-1])}</span>"
    srcs = "".join(f"<span class='src'>{SOURCE_AR.get(s, s)}</span>" for s in res.get("matched_by") or [])
    body = (res.get("snippet") or res.get("content") or "").replace("**", "")
    body = re.sub(r"\n{2,}", "\n", body).strip()
    body = body if len(body) <= 330 else body[:330] + " …"
    hit = any(contains(res.get("content", ""), x) for x in needles or [])
    return (
        f"<div class='psg{' hit' if hit else ''}'><div class='ph'><span class='pn'>{n}</span>"
        f"<span class='pw' dir='auto'>{where}</span>{srcs}<span class='ps'>{res.get('score', 0):.3f}</span></div>"
        f"<div class='pb' dir='auto'>{highlight(body, needles)}</div></div>"
    )


def question_card(q: dict, runs: list[dict]) -> str:
    rows = {r["label"]: next(x for x in r["rows"] if x["id"] == q["id"]) for r in runs}
    final, base = runs[-1], runs[0]
    fr = rows[final["label"]]
    chips = "".join(f"<span class='rk'><i>{esc(r['short'])}</i>{rank_chip(rows[r['label']])}</span>" for r in runs)
    history = ""
    if q.get("history"):
        turns = "".join(
            f"<div class='turn {m['role']}'><b>{'المستخدم' if m['role'] == 'user' else 'المساعد'}:</b> {esc(m['content'])}</div>"
            for m in q["history"]
        )
        history = f"<div class='hist'>{turns}</div>"
    rewritten = ""
    if fr.get("rewritten_query"):
        rewritten = f"<div class='rw'>أُعيدت صياغته للبحث: <span dir='auto'>{esc(fr['rewritten_query'])}</span></div>"
    needles = q.get("evidence_any") or []
    top = "".join(passage_html(res, needles, i) for i, res in enumerate(fr["results"][:3], start=1))
    if not fr["results"]:
        top = "<div class='none'>لم يُرجع النظام أي مقطع (أقل من حد الصلة).</div>"
    answers = ""
    if "answers" in final or "answers" in base:
        parts = []
        for r in (base, final):
            a = next((x for x in r.get("answers", []) if x["id"] == q["id"]), None)
            if a is None:
                continue
            mark = "<span class='chip ok'>صحيحة</span>" if a["correct"] else "<span class='chip bad'>غير صحيحة</span>"
            text = a["answer"] or (a.get("error") or "")
            text = text if len(text) <= 360 else text[:360] + " …"
            parts.append(
                f"<div class='ans'><div class='ah'><b>{esc(r['short'])}</b> {mark} <span class='sec'>{a['seconds']} ث</span></div>"
                f"<div dir='auto'>{esc(text)}</div></div>"
            )
        answers = f"<div class='answers'>{''.join(parts)}</div>"
    expected = esc(q.get("expected_answer") or "لا توجد إجابة في الملفات — المتوقع أن يرفض النظام.")
    return f"""
<section class="card">
  <div class="qh"><span class="qid">{esc(q['id'])}</span><span class="cat">{esc(CATEGORY_AR.get(q['category'], q['category']))}</span>{chips}</div>
  {history}
  <div class="q" dir="auto">{esc(q['question'])}</div>
  {rewritten}
  <div class="exp"><b>الإجابة الصحيحة:</b> <span dir="auto">{expected}</span></div>
  <div class="lbl">أعلى 3 مقاطع في النظام الجديد ({esc(final['short'])})</div>
  {top}
  {answers}
</section>"""


CSS = """
@page { size: A4; margin: 15mm 14mm 16mm 14mm;
  @bottom-center { content: counter(page); font-family: 'Inter'; font-size: 8pt; color: #8a8a93; }
  @top-left { content: "Workbook · Retrieval evaluation"; font-family: 'Inter'; font-size: 7.5pt; color: #a1a1aa; } }
@page cover { margin: 0; @bottom-center { content: none; } @top-left { content: none; } }
:root { --fg:#0c0c10; --fg2:#3f3f46; --muted:#6b6b76; --line:#e6e6ea; --soft:#f6f6f8; --accent:#0066ff; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: 'Plex Arabic', 'Inter', sans-serif; font-size: 9.8pt; line-height: 1.65; color: var(--fg); margin: 0; }
.en, .num, .ps, .qid, code { font-family: 'Inter', sans-serif; direction: ltr; unicode-bidi: isolate; }
code { font-family: 'JB Mono', 'Plex Arabic', monospace; font-size: .85em; background: var(--soft); border: 1px solid var(--line); border-radius: 4px; padding: 0 1mm; }
.cover { page: cover; height: 297mm; padding: 30mm 22mm 20mm; display: flex; flex-direction: column; background: #fafafb; }
.cover .kicker { color: var(--accent); font-weight: 600; font-size: 11pt; }
.cover h1 { font-size: 27pt; line-height: 1.35; margin: 4mm 0; }
.cover .lead { font-size: 12pt; color: var(--fg2); max-width: 150mm; }
.kpis { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5mm; margin-top: 14mm; }
.kpi { background: #fff; border: 1px solid var(--line); border-radius: 10px; padding: 5mm; }
.kpi .k { color: var(--muted); font-size: 9pt; }
.kpi .v { font-family: 'Inter'; font-size: 22pt; font-weight: 700; direction: ltr; text-align: right; }
.kpi .d { font-size: 9pt; color: #0a8a4a; }
.cover .meta { margin-top: auto; color: var(--muted); font-size: 9pt; border-top: 1px solid var(--line); padding-top: 4mm; }
h2 { break-before: page; font-size: 17pt; margin: 0 0 2mm; }
h2 .num { color: var(--accent); font-size: 12pt; margin-inline-end: 2mm; }
h2 + .sub { color: var(--muted); margin: 0 0 5mm; padding-bottom: 3mm; border-bottom: 1px solid var(--line); }
h3 { font-size: 12pt; margin: 6mm 0 2mm; break-after: avoid; }
p { margin: 0 0 2.5mm; }
ul { margin: 1mm 0 3mm; padding-inline-start: 5mm; } li { margin-bottom: 1mm; }
table.grid { width: 100%; border-collapse: collapse; margin: 2mm 0 5mm; font-size: 9pt; }
table.grid th, table.grid td { border-bottom: 1px solid var(--line); padding: 1.6mm 2mm; text-align: start; vertical-align: middle; }
table.grid thead th { font-size: 8.5pt; color: var(--muted); font-weight: 600; }
table.grid .rowh { font-weight: 600; width: 34%; } .n { color: var(--muted); font-weight: 400; }
.bar { position: relative; height: 4.6mm; background: var(--soft); border-radius: 3px; overflow: hidden; min-width: 22mm; }
.bar span { position: absolute; inset-block: 0; inset-inline-start: 0; background: #cfe0ff; }
.bar b { position: relative; font-family: 'Inter'; font-size: 8pt; padding-inline-start: 1.5mm; line-height: 4.6mm; }
.box { border: 1px solid var(--line); border-radius: 8px; padding: 3mm 4mm; margin: 2mm 0 4mm; background: #fff; break-inside: avoid; }
.flow { display: flex; flex-wrap: wrap; gap: 2mm; align-items: center; margin: 3mm 0 5mm; }
.flow span { border: 1px solid var(--line); background: var(--soft); border-radius: 6px; padding: 1mm 2.4mm; font-size: 8.8pt; }
.flow i { color: var(--muted); font-style: normal; }
.card { border: 1px solid var(--line); border-radius: 9px; padding: 3mm 3.6mm; margin: 0 0 4mm; }
.qh, .q, .exp { break-after: avoid; } .psg, .ans { break-inside: avoid; }
.qh { display: flex; flex-wrap: wrap; align-items: center; gap: 1.6mm; margin-bottom: 1.5mm; }
.qid { font-weight: 700; font-size: 8.5pt; color: var(--accent); }
.cat { font-size: 8pt; background: var(--soft); border-radius: 4px; padding: 0 1.6mm; color: var(--fg2); }
.rk { display: inline-flex; align-items: center; gap: .8mm; font-size: 7.6pt; color: var(--muted); }
.rk i { font-style: normal; font-family: 'Inter'; }
.chip { font-family: 'Inter', 'Plex Arabic'; font-size: 7.6pt; border-radius: 4px; padding: 0 1.4mm; font-weight: 600; }
.chip.ok { background: #e3f6ea; color: #0a7a40; } .chip.mid { background: #e8f0ff; color: #1d4fd8; }
.chip.warn { background: #fff4dc; color: #9a6200; } .chip.bad { background: #fde8e8; color: #b42318; }
.q { font-size: 10.6pt; font-weight: 600; margin: 1mm 0; }
.hist { font-size: 8.4pt; color: var(--fg2); background: var(--soft); border-radius: 6px; padding: 1.2mm 2.4mm; margin: 1mm 0; }
.rw { font-size: 8.4pt; color: #1d4fd8; }
.exp { font-size: 8.8pt; color: var(--fg2); margin: 1mm 0 2mm; }
.lbl { font-size: 8pt; color: var(--muted); margin: 1.5mm 0 1mm; font-weight: 600; }
.psg { border: 1px solid var(--line); border-radius: 6px; padding: 1.4mm 2.2mm; margin-bottom: 1.4mm; }
.psg.hit { border-color: #9fd8b5; background: #f6fcf8; }
.ph { display: flex; align-items: center; gap: 1.6mm; font-size: 8pt; color: var(--muted); }
.pn { font-family: 'Inter'; font-weight: 700; color: var(--fg); }
.pw { flex: 1; color: var(--fg2); font-weight: 600; } .sec { color: var(--muted); font-weight: 400; }
.src { background: var(--soft); border-radius: 3px; padding: 0 1.2mm; font-size: 7.4pt; }
.ps { font-size: 7.8pt; }
.pb { font-size: 8.5pt; line-height: 1.55; color: var(--fg2); white-space: pre-wrap; margin-top: .6mm; }
mark { background: #fff1a8; color: inherit; border-radius: 2px; }
.none { font-size: 8.5pt; color: var(--muted); }
.answers { display: grid; grid-template-columns: 1fr 1fr; gap: 2mm; margin-top: 1.5mm; }
.ans { border-top: 1px dashed var(--line); padding-top: 1.2mm; font-size: 8.4pt; }
.ah { margin-bottom: .6mm; }
pre { font-family: 'JB Mono', 'Plex Arabic', monospace; font-size: 7.8pt; direction: ltr; text-align: left; background: var(--soft); border: 1px solid var(--line); border-radius: 6px; padding: 3mm; white-space: pre-wrap; line-height: 1.45; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm; }
"""


def build(runs: list[dict], gold: list[dict], narrative: dict) -> str:
    base, final = runs[0], runs[-1]
    bs, fs = base["summary"], final["summary"]

    def kpi(label: str, key: str) -> str:
        b, f = bs.get(key), fs.get(key)
        delta = "" if b is None or f is None else f"<bdi>{(f - b) * 100:+.0f}</bdi> نقطة · كان <bdi>{pct(b)}</bdi>"
        return f"<div class='kpi'><div class='k'>{label}</div><div class='v'>{pct(f)}</div><div class='d'>{delta}</div></div>"

    kpis = kpi("أول نتيجة صحيحة Hit@1", "hit@1") + kpi("ضمن أول 3 Hit@3", "hit@3")
    kpis += kpi("دقة الإجابة النهائية", "answer_accuracy") if fs.get("answer_accuracy") is not None else kpi("ضمن أول 5", "hit@5")
    cards = "".join(question_card(q, runs) for q in gold)
    return f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>Workbook retrieval evaluation</title>
<style>{fonts_css()}{CSS}</style></head><body>
<div class="cover">
  <div class="kicker">Workbook · تقرير اختبار</div>
  <h1>اختبار حقيقي لنظام البحث والاسترجاع<br>قبل وبعد التطوير</h1>
  <p class="lead">{narrative['lead']}</p>
  <div class="kpis">{kpis}</div>
  <div class="meta">{narrative['meta']}</div>
</div>
{narrative['body_before']}
<h2><span class="num">03</span>النتائج</h2>
<p class="sub">نفس الملفات ونفس الأسئلة على كل الإعدادات. الأعمدة من اليمين: النظام القديم ثم مراحل النظام الجديد.</p>
{summary_table(runs)}
<h3>حسب نوع السؤال (Hit@3)</h3>
{category_table(runs)}
{narrative['results_notes']}
<h2><span class="num">04</span>كل سؤال وما الذي رجع له</h2>
<p class="sub">لكل سؤال: ترتيب أول مقطع صحيح في كل إعداد، وأعلى 3 مقاطع رجعت في النظام الجديد (المقطع المُظلَّل بالأخضر يحتوي الدليل، والنص المُعلَّم بالأصفر هو الدليل نفسه)، ثم إجابة الموديل قبل وبعد.</p>
{cards}
{narrative['body_after']}
</body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+")
    ap.add_argument("--titles", required=True, help="comma-separated column titles")
    ap.add_argument("--shorts", required=True, help="comma-separated short names")
    ap.add_argument("--narrative", default=str(HERE / "narrative.py"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    runs = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.results]
    for r, t, s in zip(runs, args.titles.split(","), args.shorts.split(","), strict=True):
        r["title"], r["short"] = t, s
    gold = [json.loads(x) for x in (ROOT / "gold.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    ns: dict = {"__file__": str(Path(args.narrative).resolve())}
    exec(Path(args.narrative).read_text(encoding="utf-8"), ns)  # noqa: S102 - local, trusted template
    html_text = build(runs, gold, ns["narrative"](runs, gold))
    out_html = HERE / "report.build.html"
    out_html.write_text(html_text, encoding="utf-8")
    out = Path(args.out).resolve()
    subprocess.run(
        [str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out}", out_html.as_uri()],
        check=True,
        timeout=300,
    )
    print(f"wrote {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
_ = norm
