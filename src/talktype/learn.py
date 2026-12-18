"""Learn from the user's edits.

A few seconds after a dictation is pasted, the focused field is re-read (see
uia.py). If the user corrected a word or two, that correction becomes a
candidate; a correction seen twice is promoted into the dictionary as a
sounds-like entry, so the same mistake fixes itself from then on.

Everything stays on this machine: candidates live in learned.json next to the
other settings, and only short before/after word pairs are stored — never the
dictated text itself.
"""

import difflib
import json
import logging
import re
import time
from pathlib import Path

from talktype import paths
from talktype.dictionary import DictEntry, Dictionary

log = logging.getLogger(__name__)

PROMOTE_AFTER = 2  # seen this many times -> added to the dictionary
MAX_PHRASE_CHARS = 40
MAX_CANDIDATES = 300
_WINDOW_MIN_SIMILARITY = 0.5


def _words(text: str) -> list[str]:
    return re.findall(r"\S+", text)


def _norm(word: str) -> str:
    return word.strip(".,!?;:…\"'()[]{}").lower()


def extract_corrections(pasted: str, observed: str) -> list[tuple[str, str]]:
    """(wrong, right) pairs: what we pasted vs. what the user made of it.

    `observed` is the whole field, which may hold more than our paste; the
    best-matching window is located first. Conservative by design: only
    replacements of up to 3 words, and only when the field clearly still
    contains our dictation.
    """
    pasted_words = _words(pasted)
    observed_words = _words(observed)
    if not pasted_words or not observed_words:
        return []
    if " ".join(pasted_words) in " ".join(observed_words):
        return []  # untouched

    # Find the window of the field that corresponds to our paste.
    n = len(pasted_words)
    lo, hi = max(1, int(n * 0.7)), int(n * 1.3) + 1
    best_ratio, best_window = 0.0, None
    pasted_norm = [_norm(w) for w in pasted_words]
    for size in range(lo, min(hi, len(observed_words)) + 1):
        for start in range(0, len(observed_words) - size + 1):
            window = observed_words[start : start + size]
            ratio = difflib.SequenceMatcher(
                a=pasted_norm, b=[_norm(w) for w in window]
            ).quick_ratio()
            if ratio > best_ratio:
                best_ratio, best_window = ratio, window
    if best_window is None or best_ratio < _WINDOW_MIN_SIMILARITY:
        return []  # the paste is gone or unrecognizable — learn nothing

    matcher = difflib.SequenceMatcher(
        a=[_norm(w) for w in pasted_words], b=[_norm(w) for w in best_window]
    )
    corrections: list[tuple[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "replace" or i2 - i1 > 3 or j2 - j1 > 3:
            continue
        wrong = " ".join(_norm(w) for w in pasted_words[i1:i2])
        right = " ".join(w.strip(".,!?;:…\"'") for w in best_window[j1:j2])
        if not wrong or not right:
            continue
        if wrong == right.lower() and right.islower():
            continue  # nothing actually changed
        if len(wrong) > MAX_PHRASE_CHARS or len(right) > MAX_PHRASE_CHARS:
            continue
        if _norm(right) == wrong and not any(c.isupper() for c in right):
            continue
        corrections.append((wrong, right))
    return corrections


class Learner:
    """Counts corrections across sessions and promotes repeat offenders."""

    def __init__(self, dictionary: Dictionary, path: Path | None = None):
        self.dictionary = dictionary
        self.path = path or paths.learned_file()
        self.candidates: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            self.candidates = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.exception("Failed to load learned.json")

    def _save(self) -> None:
        try:
            if len(self.candidates) > MAX_CANDIDATES:
                # Keep the most recent ones.
                items = sorted(
                    self.candidates.items(),
                    key=lambda kv: kv[1].get("last_seen", 0),
                    reverse=True,
                )[:MAX_CANDIDATES]
                self.candidates = dict(items)
            self.path.write_text(
                json.dumps(self.candidates, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError:
            log.exception("Failed to save learned.json")

    def _known(self, wrong: str) -> bool:
        wrong_l = wrong.lower()
        for entry in self.dictionary.entries:
            if wrong_l == entry.phrase.lower():
                return True
            if any(wrong_l == s.lower() for s in entry.sounds_like):
                return True
        return False

    def observe(self, pasted: str, observed: str) -> list[tuple[str, str]]:
        """Record corrections; return the pairs promoted to the dictionary now."""
        promoted: list[tuple[str, str]] = []
        corrections = extract_corrections(pasted, observed)
        if not corrections:
            return promoted
        now = int(time.time())
        for wrong, right in corrections:
            if self._known(wrong):
                continue
            key = f"{wrong}\u2192{right}"
            item = self.candidates.setdefault(key, {"count": 0})
            item["count"] += 1
            item["last_seen"] = now
            if item["count"] >= PROMOTE_AFTER:
                self.dictionary.entries.append(
                    DictEntry(phrase=right, sounds_like=[wrong])
                )
                promoted.append((wrong, right))
                del self.candidates[key]
        if promoted:
            try:
                self.dictionary.save()
            except OSError:
                log.exception("Failed to save dictionary after auto-learn")
        self._save()
        return promoted
