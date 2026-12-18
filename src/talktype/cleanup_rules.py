"""Rule-based cleanup: filler removal, punctuation normalization, sentence casing.

Whisper/Parakeet already punctuate reasonably; these rules are corrective.
Filler lists are per-language JSON resources in talktype/resources/.
"""

import json
import logging
import re

from talktype import paths
from talktype.config import Settings

log = logging.getLogger(__name__)

# Languages written without letter case (casing rules are skipped).
UNCASED_LANGUAGES = {"he", "ar", "zh", "ja", "ko", "th", "ka", "yi", "fa", "ur"}

_filler_cache: dict[str, list[str]] = {}


def load_fillers(language: str) -> list[str]:
    if language in _filler_cache:
        return _filler_cache[language]
    path = paths.resources_dir() / f"fillers_{language}.json"
    fillers: list[str] = []
    if path.exists():
        try:
            fillers = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.exception("Bad filler list %s", path)
    _filler_cache[language] = fillers
    return fillers


def remove_fillers(text: str, language: str, extra: list[str] | None = None) -> str:
    fillers = sorted(set(load_fillers(language) + (extra or [])), key=len, reverse=True)
    if not fillers:
        return text
    single = [f for f in fillers if " " not in f]
    multi = [f for f in fillers if " " in f]
    if single:
        pattern = "|".join(re.escape(f) for f in single)
        # A filler counts only when it stands alone between boundaries (start/end,
        # punctuation, or spaces) — "um, " / ", uh," / " hmm." etc.
        text = re.sub(
            rf"(?:(?<=^)|(?<=[\s,.!?…]))(?:{pattern})(?=$|[\s,.!?…])",
            "",
            text,
            flags=re.IGNORECASE,
        )
    if multi:
        # Phrases like "you know" / "I mean" are often real grammar ("let you
        # know that…"), so they only count as fillers when punctuation sets
        # them off on at least one side (", you know," / "I mean, …").
        pattern = "|".join(re.escape(f) for f in multi)
        text = re.sub(
            rf"(?:(?:(?<=^)|(?<=[\s,.!?…]))(?:{pattern})(?=[,.!?…])"
            rf"|(?:(?<=^)|(?<=[,.!?…]\s))(?:{pattern})(?=$|[\s,.!?…]))",
            "",
            text,
            flags=re.IGNORECASE,
        )
    if language == "en":
        # Collapse stutters left behind ("we uh we" -> "we we" -> "we"). English
        # only: doubling is meaningful in Hebrew (יום יום) and some languages.
        text = re.sub(r"\b([\w']+)(?:\s+\1\b)+", r"\1", text, flags=re.IGNORECASE)
    return normalize_punctuation(text)


def normalize_punctuation(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)  # collapse spaces but keep newlines
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"[ \t]+([,.!?;:…])", r"\1", text)  # no space before punctuation
    text = re.sub(r"([,;:])(?=\S)", r"\1 ", text)  # space after commas/colons
    text = re.sub(r"([.!?])(?=[A-Za-z֐-׿])", r"\1 ", text)  # space after sentence end
    text = re.sub(r",{2,}", ",", text)
    text = re.sub(r"(?<!\.)\.\.(?!\.)", ".", text)  # ".." -> "." but keep "..."
    text = re.sub(r"^[,.;:\s]+", "", text)  # dangling leading punctuation
    text = re.sub(r",\s*([.!?])", r"\1", text)  # ", ." -> "."
    text = re.sub(r",\s*,", ",", text)
    return text.strip()


def fix_casing(text: str, language: str) -> str:
    if language in UNCASED_LANGUAGES or not text:
        return text
    # Capitalize the first letter of the text and after sentence-ending punctuation.
    def cap(match: re.Match) -> str:
        return match.group(1) + match.group(2).upper()

    text = re.sub(r"(^|[.!?…]\s+|\n\s*)([a-z])", cap, text)
    text = re.sub(r"\bi\b", "I", text)  # standalone lowercase "i" in English-like text
    return text


SPOKEN_PUNCTUATION = {
    "en": [
        (r"\bnew paragraph\b[,.]?", "\n\n"),
        (r"\bnew line\b[,.]?", "\n"),
        (r"\bquestion mark\b", "?"),
        (r"\bexclamation (?:point|mark)\b", "!"),
        (r"\bfull stop\b", "."),
        (r"\bperiod\b", "."),
        (r"\bcomma\b", ","),
    ],
    "he": [
        (r"שורה חדשה[,.]?", "\n"),
        (r"פסקה חדשה[,.]?", "\n\n"),
        (r"סימן שאלה", "?"),
        (r"נקודה", "."),
        (r"פסיק", ","),
    ],
}


def apply_spoken_punctuation(text: str, language: str) -> str:
    for pattern, repl in SPOKEN_PUNCTUATION.get(language, []):
        text = re.sub(pattern, repl, text, flags=re.IGNORECASE)
    # Attach inserted punctuation to the preceding word.
    text = re.sub(r"\s+([,.?!])", r"\1", text)
    return text


def apply_trailing_period(text: str, mode: str) -> str:
    if not text:
        return text
    if mode == "strip" and text.endswith("."):
        return text[:-1]
    if mode == "smart" and text.endswith(".") and text.count(".") == 1 and len(text) < 60:
        return text[:-1]
    return text


def clean(text: str, language: str, settings: Settings) -> str:
    if not settings.cleanup_enabled:
        return text.strip()
    if settings.spoken_punctuation:
        text = apply_spoken_punctuation(text, language)
    if settings.remove_fillers:
        text = remove_fillers(text, language, settings.custom_fillers)
    text = normalize_punctuation(text)
    if settings.fix_casing:
        text = fix_casing(text, language)
    text = apply_trailing_period(text, settings.trailing_period)
    return text
