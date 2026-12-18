"""Optional LLM rewrite. Off by default; rule-based cleanup is the default path.

Providers:
- "ollama"  — a local Ollama server (http://localhost:11434). Text stays on-device.
- "openai" / "anthropic" / "groq" / "gemini" — cloud APIs with the user's own
  key. These are the ONLY code paths that ever send transcript text off the
  machine, and the settings UI warns about that explicitly. Gemini has a
  no-card free tier (AI Studio key), but on that tier Google may use prompts
  to improve its products — the UI says so.

Future: Windows Phi Silica (on-device Rewrite skill via the Windows AI APIs) is a
planned fourth backend once its GPU/CPU rollout leaves Insider builds.

On any failure the rule-cleaned text is used unchanged.
"""

import logging

import httpx

from talktype.config import Settings

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0
KEYRING_SERVICE = "TalkType"

DEFAULT_MODELS = {
    "ollama": "llama3.2",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-4-5-20251001",
    "groq": "llama-3.3-70b-versatile",
    "gemini": "gemini-3.5-flash-lite",
}

# Gemini's OpenAI-compatible endpoint; the Bearer token is the AI Studio key.
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"

LOCAL_PROVIDERS = {"ollama"}  # no API key, nothing leaves the machine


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


def _openai_style(
    base_url: str,
    api_key: str,
    model: str,
    system: str,
    text: str,
    timeout: float = TIMEOUT_SECONDS,
) -> str:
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
        timeout=timeout,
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


def rewrite(text: str, settings: Settings, hint: str = "") -> str:
    """Return the LLM-rewritten text, or the input unchanged on any failure.

    `hint` is an optional context-formatting suffix for the system prompt
    (e.g. chat vs email vs terminal target).
    """
    if not settings.llm_enabled or not text.strip():
        return text
    prompt = settings.llm_prompt + hint
    provider = settings.llm_provider
    if provider in LOCAL_PROVIDERS:
        api_key = "ollama"  # Ollama ignores the Authorization header
    else:
        api_key = get_api_key(provider)
        if not api_key:
            log.warning("LLM cleanup enabled but no API key stored for %s", provider)
            return text
    model = settings.llm_model or DEFAULT_MODELS.get(provider, "")
    try:
        if provider == "ollama":
            base = settings.llm_ollama_url.rstrip("/")
            # Local models cold-load into RAM on the first call; allow extra time.
            return _openai_style(
                f"{base}/v1", api_key, model, prompt, text, timeout=30.0
            )
        if provider == "openai":
            return _openai_style("https://api.openai.com/v1", api_key, model, prompt, text)
        if provider == "groq":
            return _openai_style("https://api.groq.com/openai/v1", api_key, model, prompt, text)
        if provider == "gemini":
            return _openai_style(GEMINI_BASE_URL, api_key, model, prompt, text)
        if provider == "anthropic":
            return _anthropic(api_key, model, prompt, text)
        log.warning("Unknown LLM provider %r", provider)
    except Exception:
        log.exception("LLM cleanup failed; using rule-cleaned text")
    return text
