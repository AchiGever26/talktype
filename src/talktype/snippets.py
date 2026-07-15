"""Voice snippets: say a trigger phrase, get a saved template.

Exact match replaces the whole output; prefix match fills `{rest}` with what
followed the trigger. Placeholders: {rest}, {date}, {time}, {clipboard}.
"""

import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from talktype import paths

log = logging.getLogger(__name__)


@dataclass
class Snippet:
    trigger: str
    template: str


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().strip()
    text = re.sub(r"[^\w\s]", "", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def _fill_placeholders(template: str, rest: str) -> str:
    now = datetime.now()
    clipboard = ""
    if "{clipboard}" in template:
        try:
            from talktype.inject import get_clipboard_text

            clipboard = get_clipboard_text()
        except Exception:
            log.exception("Could not read clipboard for snippet")
    return (
        template.replace("{rest}", rest)
        .replace("{date}", now.strftime("%Y-%m-%d"))
        .replace("{time}", now.strftime("%H:%M"))
        .replace("{clipboard}", clipboard)
    )


class Snippets:
    def __init__(self, path: Path | None = None):
        self.path = path or paths.snippets_file()
        self.items: list[Snippet] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.items = [
                Snippet(trigger=s.get("trigger", ""), template=s.get("template", ""))
                for s in data
                if s.get("trigger")
            ]
        except (OSError, json.JSONDecodeError):
            log.exception("Failed to load snippets")

    def save(self) -> None:
        self.path.write_text(
            json.dumps([asdict(s) for s in self.items], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def triggers(self) -> list[str]:
        return [s.trigger for s in self.items]

    def apply(self, text: str) -> str:
        normalized = _normalize(text)
        if not normalized:
            return text
        # Longest triggers first so the most specific one wins.
        for snippet in sorted(self.items, key=lambda s: len(s.trigger), reverse=True):
            trig = _normalize(snippet.trigger)
            if not trig:
                continue
            if normalized == trig:
                return _fill_placeholders(snippet.template, "")
            if normalized.startswith(trig + " "):
                # Recover the untouched remainder from the original text by
                # dropping the same number of words the trigger consumed.
                n_words = len(trig.split())
                rest = " ".join(text.split()[n_words:])
                return _fill_placeholders(snippet.template, rest)
        return text
