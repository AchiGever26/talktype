"""Custom dictionary: teach TalkType names and jargon.

Each entry has a canonical `phrase`, optional `sounds_like` variants, and an
optional `replacement` (defaults to the phrase). Two mechanisms:
1. Biasing at transcription time — phrases feed Whisper's hotwords/initial_prompt.
2. Post-processing — sounds-like variants (and mis-cased matches) are replaced
   with the canonical form. Works for every engine, including Parakeet.
"""

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from talktype import paths

log = logging.getLogger(__name__)

MAX_PROMPT_CHARS = 600  # keep initial_prompt well under Whisper's token budget


@dataclass
class DictEntry:
    phrase: str
    sounds_like: list[str] = field(default_factory=list)
    replacement: str = ""

    @property
    def target(self) -> str:
        return self.replacement or self.phrase


class Dictionary:
    def __init__(self, path: Path | None = None):
        self.path = path or paths.dictionary_file()
        self.entries: list[DictEntry] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.entries = [
                DictEntry(
                    phrase=e.get("phrase", ""),
                    sounds_like=list(e.get("sounds_like", [])),
                    replacement=e.get("replacement", ""),
                )
                for e in data
                if e.get("phrase")
            ]
        except (OSError, json.JSONDecodeError):
            log.exception("Failed to load dictionary")

    def save(self) -> None:
        self.path.write_text(
            json.dumps([asdict(e) for e in self.entries], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def hotwords(self) -> str:
        return " ".join(e.phrase for e in self.entries)

    def initial_prompt(self) -> str:
        if not self.entries:
            return ""
        prompt = "Glossary: " + ", ".join(e.phrase for e in self.entries) + "."
        return prompt[:MAX_PROMPT_CHARS]

    def apply(self, text: str) -> str:
        """Replace sounds-like variants and mis-cased phrase matches with the canonical form."""
        for entry in self.entries:
            variants = list(entry.sounds_like)
            # Also correct the casing of the phrase itself ("pyside6" -> "PySide6").
            variants.append(entry.phrase)
            for variant in variants:
                if not variant:
                    continue
                # Hebrew attaches one-letter prefixes (ל, ב, ו, …) to words:
                # "לתל אבים" must still match variant "תל אבים", keeping the prefix.
                pattern = re.compile(
                    rf"(?<!\w)(?P<prefix>[ובכלמשה])?{re.escape(variant)}(?!\w)",
                    re.IGNORECASE,
                )
                target = entry.target.replace("\\", "\\\\")
                text = pattern.sub(lambda m, t=target: (m.group("prefix") or "") + t, text)
        return text
