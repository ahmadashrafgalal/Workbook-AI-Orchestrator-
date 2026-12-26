"""Supported provider kinds. Adding a kind = one entry here (plus a client if it isn't OpenAI-compatible)."""

from dataclasses import dataclass

from workbook.infrastructure.llm.base import LLMClient, ModelManager
from workbook.infrastructure.llm.ollama import OllamaModelManager
from workbook.infrastructure.llm.openai_compat import OpenAICompatibleClient


@dataclass(frozen=True)
class ProviderKind:
    key: str
    label: str
    default_base_url: str
    requires_api_key: bool
    can_manage_models: bool = False


KINDS: dict[str, ProviderKind] = {
    k.key: k
    for k in (
        ProviderKind("ollama", "Ollama (local)", "http://ollama:11434/v1", False, can_manage_models=True),
        ProviderKind("openai", "OpenAI", "https://api.openai.com/v1", True),
        ProviderKind("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", True),
        ProviderKind("openai_compatible", "OpenAI-compatible", "", False),
        # Reads page images for document projects; serves only `ocr` models (see infrastructure/ocr).
        ProviderKind("ocr_server", "OCR server", "", False),
    )
}


def make_client(kind: str, base_url: str, api_key: str | None) -> LLMClient:
    # Every supported kind speaks the OpenAI protocol today; branch here when one doesn't.
    return OpenAICompatibleClient(base_url, api_key)


def make_model_manager(kind: str, base_url: str) -> ModelManager | None:
    return OllamaModelManager(base_url) if KINDS[kind].can_manage_models else None
