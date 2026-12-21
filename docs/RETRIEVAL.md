# Retrieval (RAG) design

How Workbook turns uploaded files into answers. Code: `infrastructure/extractors/blocks.py`,
`infrastructure/sectioning.py`, `infrastructure/textnorm.py`, `modules/knowledge/ingestion.py`,
`modules/knowledge/retrieval.py`. Evaluation: `eval/retrieval/`.

## 1. Indexing

```
file ─► blocks ─► sections (parents) ─► children ─► embedding + keyword index
```

**Blocks.** Each format is read with its structure kept: Markdown/Word/HTML headings, PDF headings
(numbered or title-case lines) with page numbers, CSV and Word table rows, and JSON records.

**Sections (parents)** follow the document, not a character count: one heading and its text, one JSON
record (article, rule, FAQ item), or a small group of table rows. A short preamble is folded into the
first subsection after it; short sibling sections (an FAQ answer, a one-line rule) stay on their own.
Sections longer than `4 × chunk size` (capped at 6000 characters) are split.

**Children** are what gets matched:

| child | from | why |
|---|---|---|
| `chunk` | overlapping windows of a section (`chunk_size`, default 600, overlap 100) | precise matching |
| `row` | one table row, written as `column: value \| …` | a row means nothing without its headers |
| `question` | the `questions` of a JSON record | users ask in their own words; the record answers |

Every child is embedded with a **contextual header**: `document title › heading path` on the first line.
This means a passage that only says "30 days" still knows it belongs to "Leave › Annual leave".

**Keyword index.** Each child also stores normalised text (`textnorm.index_text`) and a generated
`tsvector` column that combines three Postgres configurations: `simple` (exact tokens such as codes,
numbers and names), `arabic` (stems) and `english` (stems). A GIN index covers it. Normalisation unifies
أ/إ/آ→ا, ى→ي, ة→ه, removes diacritics and tatweel, converts Arabic-Indic digits, adds the joined form of codes
(`E-1042` → `e1042`, `1042`), and strips the clitic prefixes the Arabic stemmer misses (وال، بال، لل…).

**Embedding conventions.** `embedding_profiles.py` sends each model the input format it was trained on.
Qwen3-Embedding queries get `Instruct: … Query:`, e5 gets `query:`/`passage:`, nomic gets
`search_query:`/`search_document:`. Leaving these out silently costs accuracy.

## 2. Searching

```
question ─► (rewrite follow-up) ─► semantic top-N ┐
                                   keyword top-N  ├─► RRF fusion ─► (rerank) ─► filter ─► parent sections ─► amendments
                                   article no.    ┘
```

1. **Follow-up rewriting.** When there is conversation history, the agent's chat model rewrites
   "and for contractors?" into a standalone question (`query_rewrite`, on by default).
2. **Three candidate lists:**
   * *semantic*: HNSW cosine search with the model's query instruction;
   * *keyword*: an OR query over the question's meaningful words (question words and stop-words in
     MSA, Egyptian Arabic and English removed), ranked by `ts_rank_cd`;
   * *reference*: "المادة 12" / "article 12" / "البند 3" in the question matches the record's `number`
     directly. Mentioning an article by number is the most reliable signal there is.
3. **Reciprocal Rank Fusion** (k = 60; reference weighted ×2) combines the lists without calibrating scores
   across them.
4. **Rerank (optional).** A cross-encoder model, registered as a `rerank` model through any provider that
   exposes `/rerank` (TEI, Infinity, vLLM, Jina, Cohere-compatible), re-scores the top candidates.
5. **Filtering.** Candidates with cosine similarity below 0.30 are dropped, unless they are a top-3
   keyword hit or an article reference. This lets an exact code survive with a low similarity. With a
   reranker, its score decides. An agent can set its own threshold.
6. **Parent expansion.** Children are swapped for their section, de-duplicated, so the model reads the
   whole rule, FAQ answer or table rows, not a fragment.
7. **Amendments.** If a returned record is `amended`/`repealed` with `amended_by`/`repealed_by`, the
   record that replaces it is added right after it.

Agent settings: `retrieval_mode` (hybrid | semantic | keyword), `score_threshold`, `rerank_model_id`,
`query_rewrite`, `top_k`. `POST /api/knowledge/{id}/search` exposes the same knobs, plus `history`, and
returns `{query, rewritten_query, mode, reranked, results[]}`. Each result carries `section`, `snippet`
(the exact child that matched), `matched_by` and `page`.

## 3. Rules and regulations as JSON

The JSON reader recognises the usual shapes without configuration:

```json
{
  "regulation": {"id": "ORB-REG-2024", "title": "لائحة تنظيم العمل"},
  "chapters": [
    {"number": 3, "title": "الجزاءات", "articles": [
      {"number": 14, "title": "التأخير المتكرر",
       "text": "…",
       "keywords": ["تأخير", "خصم"],
       "questions": ["لو اتأخرت كتير هيتخصم مني قد ايه؟"],
       "penalties": [{"occurrence": 1, "penalty": "إنذار كتابي"}],
       "references": [15],
       "status": "amended", "amended_by": 30, "effective_date": "2024-01-01"}
    ]}
  ]
}
```

* Containers (`chapters`, `articles`, `rules`, `clauses`, `sections`, `items`, `policies`, `faqs`) give
  the heading path and the label ("المادة"/"Article", "الفصل"/"Chapter", depending on the language).
* A record is any object with a text field (`text`, `body`, `content`, `description`, `answer`, `rule`).
  It becomes **one section**. Its number, status, references, amendment and dates go into metadata.
  Every other field (penalty ladders, conditions, tables) is rendered as readable text under it.
* `questions`/`faq`/`sample_questions` become extra `question` children, so several vectors point to one
  record. `keywords`/`tags`/`synonyms` are added to its keyword index.

Guidance for whoever writes the JSON:

1. **One article = one object** with a stable `number`. Do not merge articles into one long text.
2. **Fill `questions`** with 2–5 ways people really ask, including Egyptian Arabic. This is the
   cheapest large gain.
3. **Use `status` + `amended_by`/`repealed_by`** instead of deleting old articles. Retrieval then brings
   the article in force.
4. **Keep numbers as structured fields** (`penalties`, `limits`, `days`). They are shown to the model
   verbatim, and a tool can later compute with them exactly instead of letting the model do arithmetic.
5. **Use `references`** for "see article N". They are kept as metadata for graph expansion.
