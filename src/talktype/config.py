"""Settings model with JSON persistence in %APPDATA%\\TalkType\\settings.json."""

import dataclasses
import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from talktype import paths

log = logging.getLogger(__name__)

SETTINGS_VERSION = 1


@dataclass
class Settings:
    version: int = SETTINGS_VERSION

    # Hotkeys. Combos are '+'-joined pynput-style key names, e.g. "ctrl+cmd".
    hotkey: str = "ctrl+cmd"
    hotkey_mode: str = "hold"  # "hold" (tap toggles, hold is push-to-talk) or "toggle"
    language_hotkey: str = "ctrl+alt+l"  # cycles auto -> enabled languages
    repaste_hotkey: str = "ctrl+alt+v"  # re-inserts the last dictation

    # Audio
    input_device: str | None = None  # None = system default; else device name
    max_recording_seconds: int = 300
    pause_media: bool = True  # pause playing music/video while dictating
    mic_alerts: bool = True  # toasts for silent mic / mic switch / wrong language

    # Language / engines
    language_mode: str = "auto"  # "auto" or a language code like "en", "he"
    english_engine: str = "parakeet"  # "parakeet" or "whisper"
    hebrew_engine: str = "ivrit"  # "ivrit" or "whisper"
    whisper_model: str = "base"  # fallback/multilingual model size
    device: str = "auto"  # "auto", "cpu", "cuda"
    enabled_languages: list[str] = field(default_factory=lambda: ["en"])
    # Free the loaded speech models after this many minutes without dictating
    # (0 = keep them in RAM forever for instant starts).
    unload_after_minutes: int = 15

    # Cleanup
    cleanup_enabled: bool = True
    # Adapt output to the target app (chat / email / terminal styles).
    context_formatting: bool = True
    app_style_overrides: dict[str, str] = field(default_factory=dict)
    # Per-style cleanup level: "full" (default), "light" (punctuation only), "off".
    style_cleanup_levels: dict[str, str] = field(default_factory=dict)
    # Spoken self-corrections: "scratch that", "no wait", "מחק את זה"…
    backtrack_enabled: bool = True
    # Learn from your edits: promote repeated corrections into the dictionary.
    auto_learn_words: bool = True
    remove_fillers: bool = True
    fix_casing: bool = True
    spoken_punctuation: bool = False
    trailing_period: str = "keep"  # "keep", "strip", "smart"
    custom_fillers: list[str] = field(default_factory=list)

    # LLM rewrite (opt-in). "ollama" is local; the cloud providers send text
    # off-machine with the user's own key. Rule-based cleanup stays the default.
    llm_enabled: bool = False
    llm_provider: str = "ollama"  # "ollama", "openai", "anthropic", "groq"
    llm_ollama_url: str = "http://localhost:11434"
    llm_model: str = ""  # empty = provider default
    llm_prompt: str = (
        "Rewrite this dictated text: fix grammar and punctuation, remove filler words "
        "and false starts, apply spoken self-corrections like 'no wait' or 'scratch "
        "that' (keep only the corrected version, drop the correction phrase), "
        "preserve the meaning and the language. Output only the rewritten text."
    )

    # Injection
    injection_method: str = "clipboard"  # "clipboard", "uia" (direct, paste fallback) or "typing"
    paste_delay_ms: int = 150

    # History
    history_enabled: bool = True
    history_retention_days: int = 0  # 0 = keep forever

    # UI
    play_sounds: bool = True
    show_indicator: bool = True
    launch_at_startup: bool = False
    onboarding_done: bool = False


def load() -> Settings:
    path = paths.settings_file()
    defaults = Settings()
    if not path.exists():
        return defaults
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log.exception("Failed to read settings; using defaults")
        return defaults
    known = {f.name for f in dataclasses.fields(Settings)}
    kwargs = {k: v for k, v in data.items() if k in known}
    # One-time migration: saved copies of a previous default rewrite prompt
    # follow the default forward (a customized prompt is left alone).
    old_defaults = (
        "Rewrite this dictated text: fix grammar and punctuation, remove filler "
        "words and false starts, preserve the meaning and the language. Output "
        "only the rewritten text.",
    )
    if kwargs.get("llm_prompt") in old_defaults:
        kwargs.pop("llm_prompt")
    try:
        return Settings(**kwargs)
    except TypeError:
        log.exception("Settings file has invalid values; using defaults")
        return defaults


def save(settings: Settings, path: Path | None = None) -> None:
    path = path or paths.settings_file()
    data = json.dumps(dataclasses.asdict(settings), indent=2, ensure_ascii=False)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError:
        log.exception("Failed to save settings")
        try:
            os.unlink(tmp)
        except OSError:
            pass
