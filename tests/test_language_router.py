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


def test_short_mixed_clip_tail_scan_catches_hebrew():
    # Regression: a 10 s English-then-Hebrew clip was routed pure-English
    # because the tail scan only ran on clips over 12 s; now any clip over
    # ~6 s gets an edge scan of up to half its length.
    ten_seconds = np.zeros(10 * 16000, dtype=np.float32)
    r = _router("en", {"en": 0.9, "he": 0.08}, tail_probs={"he": 0.9, "en": 0.05})
    assert r._detect(ten_seconds) == ("he", True)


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


# --- code-switched clips: each half goes to its own engine ---------------

from talktype.engines.base import TranscriptionResult  # noqa: E402

SR = 16000


class MarkerLid:
    """Labels audio by its amplitude marker: 0.1 -> en, 0.2 -> he.

    Whole-clip calls (mixed markers) report English on top with enough
    Hebrew to trip the mixed heuristic."""

    def detect_language_scores(self, audio):
        m = float(np.mean(audio))
        if m < 0.125:
            return "en", {"en": 0.9, "he": 0.05}
        if m > 0.175:
            return "he", {"he": 0.9, "en": 0.05}
        return "en", {"en": 0.55, "he": 0.4}


class FakeEngine:
    def __init__(self, name, text):
        self.name = name
        self.text = text
        self.calls = []

    def transcribe(self, audio, language=None, hotwords=None, initial_prompt=None):
        self.calls.append((len(audio), language))
        return TranscriptionResult(text=self.text, language=language or "")

    def unload(self):
        pass


def _mixed_router():
    r = LanguageRouter(Settings(enabled_languages=["en", "he"]))
    r._lid = MarkerLid()
    engines = {
        "parakeet": FakeEngine("parakeet", "EN TEXT"),
        "ivrit": FakeEngine("ivrit", "HE TEXT"),
    }
    r._get_engine = lambda key: engines[key]
    return r, engines


def test_code_switched_clip_splits_between_engines():
    # 15 s English then 10 s Hebrew.
    audio = np.concatenate(
        [np.full(15 * SR, 0.1, np.float32), np.full(10 * SR, 0.2, np.float32)]
    )
    r, engines = _mixed_router()
    result = r.transcribe(audio)
    assert result.text == "EN TEXT HE TEXT"
    assert result.language == "en"  # dominant by duration
    assert engines["parakeet"].calls and engines["parakeet"].calls[0][1] == "en"
    assert engines["ivrit"].calls and engines["ivrit"].calls[0][1] == "he"


def test_hebrew_first_switch_keeps_order():
    audio = np.concatenate(
        [np.full(10 * SR, 0.2, np.float32), np.full(15 * SR, 0.1, np.float32)]
    )
    r, engines = _mixed_router()

    # Whole-clip LID on this mix: Hebrew on top with meaningful English.
    class HeTopLid(MarkerLid):
        def detect_language_scores(self, audio):
            m = float(np.mean(audio))
            if 0.125 <= m <= 0.175:
                return "he", {"he": 0.55, "en": 0.4}
            return super().detect_language_scores(audio)

    r._lid = HeTopLid()
    result = r.transcribe(audio)
    assert result.text == "HE TEXT EN TEXT"
    assert result.language == "en"


def test_pure_english_clip_uses_one_engine():
    audio = np.full(20 * SR, 0.1, np.float32)
    r, engines = _mixed_router()
    result = r.transcribe(audio)
    assert result.text == "EN TEXT"
    assert not engines["ivrit"].calls


def test_mix_suspected_but_windows_say_one_language():
    # Whole-clip LID flagged a possible mix, but every window votes English:
    # trust the windows, do not force the Hebrew engine on the clip.
    audio = np.full(14 * SR, 0.15, np.float32)  # marker: "en top, he 0.4" = mixed

    class AllEnglishWindows(MarkerLid):
        def detect_language_scores(self, a):
            if len(a) < 6 * SR:  # window/tail calls
                return "en", {"en": 0.9, "he": 0.05}
            return "en", {"en": 0.55, "he": 0.4}  # whole clip: suspicious

    r, engines = _mixed_router()
    r._lid = AllEnglishWindows()
    result = r.transcribe(audio)
    assert result.text == "EN TEXT"
    assert not engines["ivrit"].calls


def test_english_head_before_hebrew_body_suspects_mix():
    # Whole clip and tail both score Hebrew; only the first 10 s reveal the
    # English opening. The head scan must trip the mixed heuristic.
    class HeadEnglishLid:
        def __init__(self):
            self.calls = 0

        def detect_language_scores(self, audio):
            self.calls += 1
            if self.calls == 1:  # whole clip
                return "he", {"he": 0.75, "en": 0.1}
            if self.calls == 2:  # tail (last 10 s)
                return "he", {"he": 0.9, "en": 0.03}
            return "en", {"en": 0.8, "he": 0.15}  # head (first 10 s)

    r = LanguageRouter(Settings(enabled_languages=["en", "he"]))
    r._lid = HeadEnglishLid()
    audio = np.full(19 * SR, 0.1, np.float32)
    assert r._detect(audio) == ("he", True)
