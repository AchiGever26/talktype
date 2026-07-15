"""Optional LLM rewrite via the user's own API key (OpenAI / Anthropic / Groq).

Off by default. This is the only feature that ever sends transcript text over
the network. On any failure the rule-cleaned text is used unchanged.
"""

import logging

import httpx

from talktype.config import Settings

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0
KEYRING_SERVICE = "TalkType"

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-4-5-20251001",
    "groq": "llama-3.3-70b-versatile",
}


def get_api_key(provider: str) -> str:
    try:
        import keyring

        return keyring.get_password(KEYRING_SERVICE, f"{provider}-api-key") or ""
    except Exception:
        log.exception("Failed to read API key from Credential Manager")
        return ""


def set_api_key(provider: str, key: str) -> None:
    import keyring

    if key:
        keyring.set_password(KEYRING_SERVICE, f"{provider}-api-key", key)
    else:
        try:
            keyring.delete_password(KEYRING_SERVICE, f"{provider}-api-key")
        except keyring.errors.PasswordDeleteError:
            pass


def _openai_style(base_url: str, api_key: str, model: str, system: str, text: str) -> str:
    resp = httpx.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text},
            ],
            "temperature": 0.2,
        },
        timeout=TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def _anthropic(api_key: str, model: str, system: str, text: str) -> str:
    resp = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        json={
            "model": model,
            "max_tokens": 2048,
            "system": system,
            "messages": [{"role": "user", "content": text}],
        },
        timeout=TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()["content"][0]["text"].strip()


def rewrite(text: str, settings: Settings) -> str:
    """Return the LLM-rewritten text, or the input unchanged on any failure."""
    if not settings.llm_enabled or not text.strip():
        return text
    provider = settings.llm_provider
    api_key = get_api_key(provider)
    if not api_key:
        log.warning("LLM cleanup enabled but no API key stored for %s", provider)
        return text
    model = settings.llm_model or DEFAULT_MODELS.get(provider, "")
    try:
        if provider == "openai":
            return _openai_style("https://api.openai.com/v1", api_key, model, settings.llm_prompt, text)
        if provider == "groq":
            return _openai_style("https://api.groq.com/openai/v1", api_key, model, settings.llm_prompt, text)
        if provider == "anthropic":
            return _anthropic(api_key, model, settings.llm_prompt, text)
        log.warning("Unknown LLM provider %r", provider)
    except Exception:
        log.exception("LLM cleanup failed; using rule-cleaned text")
    return text
