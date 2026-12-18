"""Routing decisions for mixed-language audio."""

import numpy as np

from talktype.config import Settings
from talktype.engines.language_router import LanguageRouter


class FakeLid:
    def __init__(self, lang, probs, tail_probs=None):
        self._lang = lang
        self._probs = probs
        self._tail_probs = tail_probs
        self.calls = 0

    def detect_language_scores(self, audio):
        self.calls += 1
        if self.calls > 1 and self._tail_probs is not None:
            return self._lang, self._tail_probs
        return self._lang, self._probs


def _router(lang, probs, enabled=("en", "he"), tail_probs=None):
    r = LanguageRouter(Settings(enabled_languages=list(enabled)))
    r._lid = FakeLid(lang, probs, tail_probs)
    return r


AUDIO = np.zeros(16000, dtype=np.float32)
LONG_AUDIO = np.zeros(20 * 16000, dtype=np.float32)


def test_pure_english_stays_english():
    r = _router("en", {"en": 0.95, "he": 0.02})
    assert r.detect_language(AUDIO) == "en"


def test_pure_hebrew_stays_hebrew():
    r = _router("he", {"he": 0.9, "en": 0.05})
    assert r.detect_language(AUDIO) == "he"


def test_mixed_with_meaningful_hebrew_prefers_hebrew_engine():
    # English wins the vote, but the clip clearly contains Hebrew: only the
    # Hebrew engine can transcribe both halves.
    r = _router("en", {"en": 0.55, "he": 0.35})
    assert r.detect_language(AUDIO) == "he"


def test_mixed_rule_disabled_when_hebrew_not_enabled():
    r = _router("en", {"en": 0.55, "he": 0.35}, enabled=("en", "fr"))
    assert r.detect_language(AUDIO) == "en"


def test_english_first_with_hebrew_tail_prefers_hebrew_engine():
    # Whole-clip LID is dominated by the English opening, but the last 10 s
    # of the clip are pure Hebrew — route to the engine that hears both.
    r = _router("en", {"en": 0.9, "he": 0.05}, tail_probs={"he": 0.9, "en": 0.05})
    assert r.detect_language(LONG_AUDIO) == "he"


def test_long_pure_english_still_english():
    r = _router("en", {"en": 0.9, "he": 0.05}, tail_probs={"en": 0.95, "he": 0.02})
    assert r.detect_language(LONG_AUDIO) == "en"


def test_short_clip_runs_lid_once():
    lid = FakeLid("en", {"en": 0.9, "he": 0.05}, tail_probs={"he": 0.9})
    r = LanguageRouter(Settings(enabled_languages=["en", "he"]))
    r._lid = lid
    assert r.detect_language(AUDIO) == "en"
    assert lid.calls == 1


def test_single_enabled_language_skips_lid():
    r = _router("en", {})
    r.settings = Settings(enabled_languages=["he"])
    assert r.detect_language(AUDIO) == "he"
