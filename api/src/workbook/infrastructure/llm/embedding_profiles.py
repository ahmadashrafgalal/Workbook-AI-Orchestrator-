"""Per-model input conventions for embedding models.

Many retrieval embedding models are trained with different prefixes for queries and documents (asymmetric
search). Sending the expected prefix measurably improves retrieval; sending none silently degrades it.
Matching is by model name so it works across Ollama, OpenAI-compatible servers and cloud providers.
"""

from __future__ import annotations

from dataclasses import dataclass

QWEN3_TASK = "Given a question, retrieve passages from company documents that answer the question"


@dataclass(frozen=True)
class EmbeddingProfile:
    query_prefix: str = ""
    document_prefix: str = ""

    def query(self, text: str) -> str:
        return f"{self.query_prefix}{text}"

    def document(self, text: str) -> str:
        return f"{self.document_prefix}{text}"


_PROFILES: list[tuple[tuple[str, ...], EmbeddingProfile]] = [
    (("qwen3-embedding", "qwen3_embedding", "gte-qwen"), EmbeddingProfile(f"Instruct: {QWEN3_TASK}\nQuery: ")),
    (("multilingual-e5", "e5-", "/e5"), EmbeddingProfile("query: ", "passage: ")),
    (("nomic-embed",), EmbeddingProfile("search_query: ", "search_document: ")),
    (
        ("mxbai-embed", "snowflake-arctic-embed", "bge-large-en", "bge-base-en", "bge-small-en"),
        EmbeddingProfile("Represent this sentence for searching relevant passages: "),
    ),
]

NONE = EmbeddingProfile()


def profile_for(model_name: str) -> EmbeddingProfile:
    name = model_name.lower()
    for needles, profile in _PROFILES:
        if any(n in name for n in needles):
            return profile
    return NONE
