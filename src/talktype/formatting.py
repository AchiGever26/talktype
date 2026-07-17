"""Context-aware formatting: the same speech should come out differently in a
Slack message, an email, and a terminal.

The foreground app (captured at recording start) maps to a style; the style
tweaks the cleanup pass and, when the LLM rewrite is enabled, adds a hint to
the rewrite prompt. Users can override the mapping per-exe in settings.
"""

import dataclasses

from talktype.config import Settings

STANDARD, CHAT, EMAIL, TERMINAL = "standard", "chat", "email", "terminal"

STYLES = (STANDARD, CHAT, EMAIL, TERMINAL)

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
}


def style_for_app(app_name: str, overrides: dict[str, str] | None = None) -> str:
    exe = (app_name or "").lower()
    if overrides:
        style = overrides.get(exe)
        if style in STYLES:
            return style
    return DEFAULT_APP_STYLES.get(exe, STANDARD)


def effective_settings(settings: Settings, style: str) -> Settings:
    """Overlay style-specific tweaks on the user's cleanup settings."""
    if style == CHAT:
        # Keep the user's explicit "strip"; otherwise smart-strip short messages.
        trailing = "strip" if settings.trailing_period == "strip" else "smart"
        return dataclasses.replace(settings, trailing_period=trailing)
    if style == TERMINAL:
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
}


def llm_hint(style: str) -> str:
    return LLM_HINTS.get(style, "")
