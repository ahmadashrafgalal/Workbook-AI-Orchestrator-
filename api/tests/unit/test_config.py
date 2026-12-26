import pytest

from workbook.core.config import Settings


@pytest.mark.parametrize("blank", ["", " "])
def test_blank_urls_switch_the_service_off(monkeypatch: pytest.MonkeyPatch, blank: str) -> None:
    monkeypatch.setenv("REDIS_URL", blank)
    monkeypatch.setenv("OLLAMA_BASE_URL", blank)
    settings = Settings(secret_key="k" * 32, encryption_key="e" * 32)
    assert settings.redis_url is None and settings.ollama_base_url is None
