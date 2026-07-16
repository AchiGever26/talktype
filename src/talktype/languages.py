"""Language choices shared by the settings UI, tray menu, and OSD flash."""

LANGUAGES: list[tuple[str, str]] = [
    ("Auto-detect", "auto"),
    ("English", "en"),
    ("עברית (Hebrew)", "he"),
    ("Deutsch", "de"),
    ("Español", "es"),
    ("Français", "fr"),
    ("Italiano", "it"),
    ("Português", "pt"),
    ("Русский", "ru"),
    ("Українська", "uk"),
    ("Polski", "pl"),
    ("Nederlands", "nl"),
    ("العربية", "ar"),
    ("中文", "zh"),
    ("日本語", "ja"),
]

_BY_CODE = {code: label for label, code in LANGUAGES}


def label_for(code: str) -> str:
    return _BY_CODE.get(code, code)


def badge_for(code: str) -> str:
    """Short badge drawn on the tray icon: 'A' for auto, else the code."""
    return "A" if code == "auto" else code.upper()
