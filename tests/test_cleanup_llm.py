from talktype import cleanup_llm
from talktype.config import Settings


def test_disabled_passthrough():
    settings = Settings(llm_enabled=False)
    assert cleanup_llm.rewrite("hello", settings) == "hello"


def test_defaults_are_private():
    settings = Settings()
    assert settings.cleanup_enabled is True  # rule-based cleanup on by default
    assert settings.llm_enabled is False  # LLM rewrite is opt-in
    assert settings.llm_provider in cleanup_llm.LOCAL_PROVIDERS  # local-first default


def test_ollama_unreachable_falls_back():
    # Port 1 is never listening; the rewrite must fail soft and return the input.
    settings = Settings(
        llm_enabled=True, llm_provider="ollama", llm_ollama_url="http://127.0.0.1:1"
    )
    assert cleanup_llm.rewrite("um hello there", settings) == "um hello there"


def test_cloud_without_key_falls_back(monkeypatch):
    monkeypatch.setattr(cleanup_llm, "get_api_key", lambda provider: "")
    settings = Settings(llm_enabled=True, llm_provider="openai")
    assert cleanup_llm.rewrite("hello", settings) == "hello"


def test_gemini_provider_registered():
    assert "gemini" in cleanup_llm.DEFAULT_MODELS
    assert "gemini" not in cleanup_llm.LOCAL_PROVIDERS  # cloud: must warn in UI
    assert cleanup_llm.GEMINI_BASE_URL.startswith(
        "https://generativelanguage.googleapis.com"
    )


def test_gemini_without_key_falls_back(monkeypatch):
    monkeypatch.setattr(cleanup_llm, "get_api_key", lambda provider: "")
    settings = Settings(llm_enabled=True, llm_provider="gemini")
    assert cleanup_llm.rewrite("hello", settings) == "hello"


def test_gemini_routes_to_openai_style(monkeypatch):
    calls = {}

    def fake_openai_style(base_url, api_key, model, system, text, timeout=10.0):
        calls.update(base=base_url, key=api_key, model=model)
        return "rewritten"

    monkeypatch.setattr(cleanup_llm, "_openai_style", fake_openai_style)
    monkeypatch.setattr(cleanup_llm, "get_api_key", lambda provider: "k123")
    settings = Settings(llm_enabled=True, llm_provider="gemini")
    assert cleanup_llm.rewrite("hello", settings) == "rewritten"
    assert calls["base"] == cleanup_llm.GEMINI_BASE_URL
    assert calls["model"] == "gemini-3.5-flash-lite"


def test_last_error_set_on_missing_key(monkeypatch):
    import talktype.cleanup_llm as m
    from talktype.config import Settings

    monkeypatch.setattr(m, "get_api_key", lambda p: "")
    m.last_error = None
    out = m.rewrite("hello", Settings(llm_enabled=True, llm_provider="gemini"))
    assert out == "hello"
    assert m.last_error and "gemini" in m.last_error


def test_last_error_cleared_on_success(monkeypatch):
    import talktype.cleanup_llm as m
    from talktype.config import Settings

    monkeypatch.setattr(m, "get_api_key", lambda p: "k")
    monkeypatch.setattr(m, "_openai_style", lambda *a, **kw: "clean")
    m.last_error = "old failure"
    out = m.rewrite("hello", Settings(llm_enabled=True, llm_provider="gemini"))
    assert out == "clean"
    assert m.last_error is None
