"""Context-aware formatting: the same speech should come out differently in a
Slack message, an email, and a terminal.

The foreground app (captured at recording start) maps to a style; the style
tweaks the cleanup pass and, when the LLM rewrite is enabled, adds a hint to
the rewrite prompt. Users can override the mapping per-exe in settings.
"""

import dataclasses

from talktype.config import Settings

STANDARD, CHAT, EMAIL, TERMINAL, PROMPT = "standard", "chat", "email", "terminal", "prompt"

STYLES = (STANDARD, CHAT, EMAIL, TERMINAL, PROMPT)

# How much cleanup a style gets: "full" (all rules), "light" (punctuation
# normalization only), "off" (raw transcript, dictionary/snippets still apply).
CLEANUP_LEVELS = ("full", "light", "off")


def cleanup_level(settings: Settings, style: str) -> str:
    level = (settings.style_cleanup_levels or {}).get(style, "full")
    return level if level in CLEANUP_LEVELS else "full"


def apply_cleanup_level(settings: Settings, level: str) -> Settings:
    """Narrow the cleanup settings to the chosen level."""
    if level == "light":
        return dataclasses.replace(
            settings, remove_fillers=False, fix_casing=False, spoken_punctuation=False,
            trailing_period="keep",
        )
    if level == "off":
        return dataclasses.replace(settings, cleanup_enabled=False, llm_enabled=False)
    return settings

# Built-in exe -> style mapping (lowercase exe names).
DEFAULT_APP_STYLES: dict[str, str] = {
    # chat: casual, short messages — drop the stiff trailing period
    "slack.exe": CHAT,
    "discord.exe": CHAT,
    "teams.exe": CHAT,
    "ms-teams.exe": CHAT,
    "whatsapp.exe": CHAT,
    "telegram.exe": CHAT,
    "signal.exe": CHAT,
    # email: full sentences, proper punctuation
    "outlook.exe": EMAIL,
    "olk.exe": EMAIL,
    "thunderbird.exe": EMAIL,
    # terminal: likely commands — don't "fix" capitalization, no trailing period
    "windowsterminal.exe": TERMINAL,
    "openconsole.exe": TERMINAL,
    "cmd.exe": TERMINAL,
    "powershell.exe": TERMINAL,
    "pwsh.exe": TERMINAL,
    "conhost.exe": TERMINAL,
    "alacritty.exe": TERMINAL,
    "wezterm-gui.exe": TERMINAL,
    # AI assistants / prompt boxes: leave the user's text as spoken (like
    # terminals, but filler removal stays on)
    "claude.exe": PROMPT,
    "chatgpt.exe": PROMPT,
    "antigravity.exe": PROMPT,
    "codex.exe": PROMPT,
    "cursor.exe": PROMPT,
    "perplexity.exe": PROMPT,
}

BROWSERS = {
    "chrome.exe",
    "msedge.exe",
    "firefox.exe",
    "brave.exe",
    "opera.exe",
    "opera_gx.exe",
    "vivaldi.exe",
    "arc.exe",
}

# For browsers, the window title reflects the active tab ("Gmail - Google
# Chrome", "WhatsApp - …"). First substring match wins; order matters.
TITLE_RULES: list[tuple[str, str]] = [
    ("gmail", EMAIL),
    ("outlook", EMAIL),
    ("proton mail", EMAIL),
    ("whatsapp", CHAT),
    ("telegram", CHAT),
    ("slack", CHAT),
    ("discord", CHAT),
    ("messenger", CHAT),
    ("perplexity", PROMPT),
    ("gemini", PROMPT),
    ("chatgpt", PROMPT),
    ("claude", PROMPT),
    ("copilot", PROMPT),
]


def style_for_app(
    app_name: str,
    window_title: str = "",
    overrides: dict[str, str] | None = None,
) -> str:
    exe = (app_name or "").lower()
    if overrides:
        style = overrides.get(exe)
        if style in STYLES:
            return style
    if exe in BROWSERS:
        title = (window_title or "").lower()
        for needle, style in TITLE_RULES:
            if needle in title:
                return style
        return STANDARD
    return DEFAULT_APP_STYLES.get(exe, STANDARD)


def effective_settings(settings: Settings, style: str) -> Settings:
    """Overlay style-specific tweaks on the user's cleanup settings."""
    if style == CHAT:
        # Keep the user's explicit "strip"; otherwise smart-strip short messages.
        trailing = "strip" if settings.trailing_period == "strip" else "smart"
        return dataclasses.replace(settings, trailing_period=trailing)
    if style == TERMINAL:
        return dataclasses.replace(settings, fix_casing=False, trailing_period="strip")
    if style == PROMPT:
        # AI prompt boxes: keep the text as spoken — no casing "fixes", no
        # added stiffness — but filler removal stays useful.
        return dataclasses.replace(settings, fix_casing=False, trailing_period="strip")
    if style == EMAIL:
        return dataclasses.replace(settings, trailing_period="keep")
    return settings


LLM_HINTS = {
    CHAT: (
        " The text will be pasted into a chat app: keep it casual and concise, "
        "no trailing period on short messages."
    ),
    EMAIL: (
        " The text will be pasted into an email: use complete sentences and "
        "proper punctuation."
    ),
    TERMINAL: (
        " The text will be pasted into a terminal: preserve it verbatim apart from "
        "removing filler words; do not change casing or add punctuation."
    ),
    PROMPT: (
        " The text is a prompt for an AI assistant: keep the user's wording and "
        "intent intact; only remove filler words and false starts."
    ),
}


def llm_hint(style: str) -> str:
    return LLM_HINTS.get(style, "")
