"""Routes each utterance to the best engine for its language.

- Pinned language: straight to that language's engine.
- Auto mode: a fast language-ID pass on a small Whisper model picks the language,
  then the utterance goes to the best engine for it (en -> Parakeet,
  he -> ivrit.ai Whisper, everything else -> multilingual Whisper).
"""

import logging
import threading

import numpy as np

from talktype.config import Settings
from talktype.engines.base import Engine, TranscriptionResult
from talktype.engines.parakeet_engine import PARAKEET_LANGUAGES, ParakeetEngine
from talktype.engines.whisper_engine import IVRIT_MODEL_ID, WhisperEngine

log = logging.getLogger(__name__)

LID_MODEL = "base"  # small enough to be near-instant, good-enough language ID

# Mixed-language clips split the language-ID probabilities, and only the
# Hebrew engine (whisper) can transcribe both languages — Parakeet garbles
# Hebrew beyond recovery. So any meaningful Hebrew signal routes to it.
MIXED_HEBREW_THRESHOLD = 0.2


class LanguageRouter:
    """Lazily loads and caches engines; thread-confined to the transcriber worker."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._engines: dict[str, Engine] = {}
        self._lid: WhisperEngine | None = None
        self._lock = threading.Lock()

    def update_settings(self, settings: Settings) -> None:
        with self._lock:
            old, self.settings = self.settings, settings
            if (
                old.whisper_model != settings.whisper_model
                or old.device != settings.device
                or old.english_engine != settings.english_engine
                or old.hebrew_engine != settings.hebrew_engine
            ):
                for engine in self._engines.values():
                    engine.unload()
                self._engines.clear()

    def _device(self) -> str:
        if self.settings.device == "cuda":
            return "cuda"
        return "cpu"

    def _get_engine(self, key: str) -> Engine:
        if key in self._engines:
            return self._engines[key]
        if key == "parakeet":
            engine: Engine = ParakeetEngine()
        elif key == "ivrit":
            engine = WhisperEngine(IVRIT_MODEL_ID, device=self._device(), name="ivrit")
        else:  # "whisper"
            engine = WhisperEngine(
                self.settings.whisper_model, device=self._device(), name="whisper"
            )
        self._engines[key] = engine
        return engine

    def _lid_engine(self) -> WhisperEngine:
        if self._lid is None:
            self._lid = WhisperEngine(LID_MODEL, device="cpu", name="lid")
        return self._lid

    def engine_key_for(self, language: str) -> str:
        if language == "en":
            return self.settings.english_engine
        if language == "he":
            return self.settings.hebrew_engine
        if language in PARAKEET_LANGUAGES and self.settings.english_engine == "parakeet":
            # Parakeet covers this language and is much faster than Whisper.
            return "parakeet"
        return "whisper"

    def detect_language(self, audio: np.ndarray) -> str:
        enabled = self.settings.enabled_languages
        if len(enabled) == 1:
            return enabled[0]
        lid = self._lid_engine()
        lang, probs = lid.detect_language_scores(audio)
        p_he = probs.get("he", 0.0)
        tail_p_he = 0.0
        if "he" in enabled and lang != "he" and len(audio) > 12 * 16000:
            # A clip that starts in one language drowns out a switch later on,
            # so a code-switched tail never moves the whole-clip score. Listen
            # to the last 10 s separately — in a mixed clip it is usually pure.
            _tail_lang, tail_probs = lid.detect_language_scores(audio[-10 * 16000 :])
            tail_p_he = tail_probs.get("he", 0.0)
        if (
            "he" in enabled
            and lang != "he"
            and max(p_he, tail_p_he) >= MIXED_HEBREW_THRESHOLD
        ):
            log.info(
                "Probably mixed-language audio (top=%s, p_he=%.2f, tail p_he=%.2f); "
                "using Hebrew engine",
                lang,
                p_he,
                tail_p_he,
            )
            return "he"
        # Constrain to the user's enabled languages when the guess is outside them.
        if enabled and lang not in enabled:
            log.debug("LID said %r, not in enabled %r; keeping detection", lang, enabled)
        return lang

    def transcribe(
        self,
        audio: np.ndarray,
        hotwords: str | None = None,
        initial_prompt: str | None = None,
    ) -> TranscriptionResult:
        with self._lock:
            mode = self.settings.language_mode
            language = self.detect_language(audio) if mode == "auto" else mode
            key = self.engine_key_for(language)
            engine = self._get_engine(key)
            log.info("Routing %.1fs audio (lang=%s) to engine %s", len(audio) / 16000, language, key)
            result = engine.transcribe(
                audio, language=language, hotwords=hotwords, initial_prompt=initial_prompt
            )
            if not result.language:
                result.language = language
            return result

    def unload_all(self) -> None:
        """Free every loaded model (idle memory release); they lazy-reload on use."""
        with self._lock:
            if not self._engines and self._lid is None:
                return
            for engine in self._engines.values():
                engine.unload()
            self._engines.clear()
            if self._lid is not None:
                self._lid.unload()
                self._lid = None
        log.info("Unloaded all speech models (idle)")

    @property
    def loaded(self) -> bool:
        return bool(self._engines) or self._lid is not None

    def preload(self) -> None:
        """Warm the engines for the user's enabled languages (call on worker thread)."""
        with self._lock:
            for lang in self.settings.enabled_languages:
                try:
                    self._get_engine(self.engine_key_for(lang))
                except Exception:
                    log.exception("Failed to preload engine for %s", lang)
            if self.settings.language_mode == "auto" and len(self.settings.enabled_languages) > 1:
                self._lid_engine()
