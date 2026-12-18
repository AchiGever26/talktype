"""Optional LLM rewrite. Off by default; rule-based cleanup is the default path.

Providers:
- "ollama"  — a local Ollama server (http://localhost:11434). Text stays on-device.
- "openai" / "anthropic" / "groq" / "gemini" — cloud APIs with the user's own
  key. These are the ONLY code paths that ever send transcript text off the
  machine, and the settings UI warns about that explicitly. Gemini has a
  no-card free tier (AI Studio key), but on that tier Google may use prompts
  to improve its products — the UI says so.
- "chatgpt" — Sign in with ChatGPT: rewrites draw on the user's ChatGPT
  Plus/Pro plan via OAuth (see chatgpt_auth.py). Per OpenAI's rules for this
  flow, requests go to the public Responses API with store=false and
  stream=true, and may not set temperature or system messages.

Future: Windows Phi Silica (on-device Rewrite skill via the Windows AI APIs) is a
planned fourth backend once its GPU/CPU rollout leaves Insider builds.

On any failure the rule-cleaned text is used unchanged.
"""

import json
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
    "chatgpt": "",  # resolved from the signed-in account's model list
}

# Providers that authenticate by sign-in instead of a stored API key.
OAUTH_PROVIDERS = {"chatgpt"}

# Why the last rewrite fell back to rule-cleaned text (None after a success).
# The app shows it to the user once per distinct message, so provider problems
# (bad key, no credits, expired login) don't fail silently.
last_error: str | None = None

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


def _chatgpt_plan(token: str, model: str, instructions: str, text: str) -> str:
    """Responses API on the user's ChatGPT plan. store=false + stream=true are
    mandatory in this flow; the reply is assembled from output_text deltas and
    only trusted once response.completed arrives."""
    chunks: list[str] = []
    completed = False
    with httpx.stream(
        "POST",
        "https://api.openai.com/v1/responses",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "model": model,
            "instructions": instructions,
            # The plan endpoint requires the list form ("Input must be a list").
            "input": [
                {
                    "role": "user",
                    "content": [{"type": "input_text", "text": text}],
                }
            ],
            "store": False,
            "stream": True,
        },
        timeout=TIMEOUT_SECONDS * 3,
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                event = json.loads(payload)
            except json.JSONDecodeError:
                continue
            etype = event.get("type", "")
            if etype == "response.output_text.delta":
                chunks.append(event.get("delta", ""))
            elif etype == "response.completed":
                completed = True
            elif etype in ("response.failed", "error"):
                raise RuntimeError(f"ChatGPT plan request failed: {event}")
    if not completed:
        raise RuntimeError("ChatGPT plan response ended before completion")
    return "".join(chunks).strip()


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


def rewrite(
    text: str, settings: Settings, hint: str = "", fallback: str | None = None
) -> str:
    """Return the LLM-rewritten text; on any failure return `fallback` (when
    given) or the input unchanged. The pipeline passes the rule-processed text
    as fallback when `text` was deliberately left less processed for the LLM.

    `hint` is an optional context-formatting suffix for the system prompt
    (e.g. chat vs email vs terminal target).
    """
    global last_error
    failed = fallback if fallback is not None else text
    if not settings.llm_enabled or not text.strip():
        return failed
    prompt = settings.llm_prompt + hint
    provider = settings.llm_provider
    if provider in LOCAL_PROVIDERS:
        api_key = "ollama"  # Ollama ignores the Authorization header
    elif provider in OAUTH_PROVIDERS:
        from talktype import chatgpt_auth

        api_key = chatgpt_auth.get_access_token()
        if not api_key:
            log.warning("ChatGPT rewrite enabled but not signed in (or refresh failed)")
            last_error = "ChatGPT: not signed in (or the session expired) — open Settings → Cleanup"
            return failed
    else:
        api_key = get_api_key(provider)
        if not api_key:
            log.warning("LLM cleanup enabled but no API key stored for %s", provider)
            last_error = f"{provider}: no API key saved — open Settings → Cleanup"
            return failed
    model = settings.llm_model or DEFAULT_MODELS.get(provider, "")
    try:
        out: str | None = None
        if provider == "ollama":
            base = settings.llm_ollama_url.rstrip("/")
            # Local models cold-load into RAM on the first call; allow extra time.
            out = _openai_style(f"{base}/v1", api_key, model, prompt, text, timeout=30.0)
        elif provider == "openai":
            out = _openai_style("https://api.openai.com/v1", api_key, model, prompt, text)
        elif provider == "groq":
            out = _openai_style("https://api.groq.com/openai/v1", api_key, model, prompt, text)
        elif provider == "gemini":
            out = _openai_style(GEMINI_BASE_URL, api_key, model, prompt, text)
        elif provider == "chatgpt":
            if not model:
                from talktype import chatgpt_auth

                model = chatgpt_auth.pick_default_model()
            if not model:
                log.warning("No ChatGPT plan model available; using rule-cleaned text")
                last_error = "ChatGPT: no plan model available for this account"
                return failed
            out = _chatgpt_plan(api_key, model, prompt, text)
        elif provider == "anthropic":
            out = _anthropic(api_key, model, prompt, text)
        else:
            log.warning("Unknown LLM provider %r", provider)
        if out is not None:
            last_error = None
            return out
    except httpx.HTTPStatusError as exc:
        log.exception("LLM cleanup failed; using rule-cleaned text")
        detail = ""
        try:
            body = exc.response.read().decode("utf-8", "replace")
            detail = json.loads(body).get("error", {}).get("message", "") or body
        except Exception:
            pass
        code = exc.response.status_code
        last_error = f"{provider}: HTTP {code} — {detail[:160] or exc}"
    except Exception as exc:
        log.exception("LLM cleanup failed; using rule-cleaned text")
        last_error = f"{provider}: {exc}"[:200]
    return failed
