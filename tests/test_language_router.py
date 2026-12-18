"""Routing decisions for mixed-language audio."""

import numpy as np

from talktype.config import Settings
from talktype.engines.language_router import LanguageRouter


class FakeLid:
    def __init__(self, lang, probs):
        self._lang = lang
        self._probs = probs

    def detect_language_scores(self, audio):
        return self._lang, self._probs


def _router(lang, probs, enabled=("en", "he")):
    r = LanguageRouter(Settings(enabled_languages=list(enabled)))
    r._lid = FakeLid(lang, probs)
    return r


AUDIO = np.zeros(16000, dtype=np.float32)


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


def test_single_enabled_language_skips_lid():
    r = _router("en", {})
    r.settings = Settings(enabled_languages=["he"])
    assert r.detect_language(AUDIO) == "he"
