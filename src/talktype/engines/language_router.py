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

SAMPLE_RATE = 16000
LID_WINDOW_S = 5  # per-window language labels when a mix is suspected
MAX_SEGMENTS = 6  # safety cap for pathological label flip-flop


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
        return self._detect(audio)[0]

    def _edge_probs(self, audio: np.ndarray, edge: str) -> dict[str, float]:
        """Language scores for just the start or end of the clip.

        A clip that starts in one language drowns out a switch later on, so a
        code-switched edge never moves the whole-clip score. Listen to up to
        10 s — but never more than half the clip, so the window stays on one
        side of the switch. Clips under ~6 s are left to the whole-clip score."""
        if len(audio) <= 6 * SAMPLE_RATE:
            return {}
        span = min(10 * SAMPLE_RATE, len(audio) // 2)
        seg = audio[:span] if edge == "head" else audio[-span:]
        _lang, probs = self._lid_engine().detect_language_scores(seg)
        return probs

    def _detect(self, audio: np.ndarray) -> tuple[str, bool]:
        """Best single language for the clip, plus whether it looks mixed."""
        enabled = self.settings.enabled_languages
        if len(enabled) == 1:
            return enabled[0], False
        lid = self._lid_engine()
        lang, probs = lid.detect_language_scores(audio)
        if "he" in enabled and lang != "he":
            tail_probs = self._edge_probs(audio, "tail")
            p_he = max(probs.get("he", 0.0), tail_probs.get("he", 0.0))
            if p_he >= MIXED_HEBREW_THRESHOLD:
                log.info(
                    "Probably mixed-language audio (top=%s, p_he=%.2f); "
                    "using Hebrew engine",
                    lang,
                    p_he,
                )
                return "he", True
        elif lang == "he" and "en" in enabled:
            # Mirror checks: an English opening (or ending) before/after a
            # Hebrew body leaves little English in the whole-clip score.
            tail_probs = self._edge_probs(audio, "tail")
            head_probs = self._edge_probs(audio, "head")
            p_en = max(
                probs.get("en", 0.0),
                tail_probs.get("en", 0.0),
                head_probs.get("en", 0.0),
            )
            if p_en >= MIXED_HEBREW_THRESHOLD:
                return "he", True
        # Constrain to the user's enabled languages when the guess is outside them.
        if enabled and lang not in enabled:
            log.debug("LID said %r, not in enabled %r; keeping detection", lang, enabled)
        return lang, False

    def _window_runs(self, audio: np.ndarray) -> list[list]:
        """Contiguous same-language runs of ~5 s windows: [[start, end, lang], …].

        Quiet or unsure windows inherit a neighbor's label, so brief pauses
        don't fragment a run."""
        win = LID_WINDOW_S * SAMPLE_RATE
        lid = self._lid_engine()
        raw: list[list] = []
        for start in range(0, len(audio), win):
            end = min(start + win, len(audio))
            chunk = audio[start:end]
            lang = None
            if end - start >= SAMPLE_RATE and float(np.sqrt(np.mean(chunk * chunk))) > 1e-4:
                # Head-to-head Hebrew vs English: on a binary choice the model
                # is decisive even where its 99-language top pick is unsure.
                _top, probs = lid.detect_language_scores(chunk)
                p_he, p_en = probs.get("he", 0.0), probs.get("en", 0.0)
                if p_he or p_en:
                    lang = "he" if p_he >= p_en else "en"
            raw.append([start, end, lang])
        for i in range(1, len(raw)):
            if raw[i][2] is None:
                raw[i][2] = raw[i - 1][2]
        for i in range(len(raw) - 2, -1, -1):
            if raw[i][2] is None:
                raw[i][2] = raw[i + 1][2]
        runs: list[list] = []
        for start, end, lang in raw:
            if lang is None:
                continue
            if runs and runs[-1][2] == lang:
                runs[-1][1] = end
            else:
                runs.append([start, end, lang])
        return runs

    def _quiet_point(self, audio: np.ndarray, around: int, radius_s: float = 1.5) -> int:
        """Snap a split to the quietest 200 ms nearby, between words."""
        frame = int(0.2 * SAMPLE_RATE)
        lo = max(0, around - int(radius_s * SAMPLE_RATE))
        hi = min(len(audio), around + int(radius_s * SAMPLE_RATE))
        best, best_energy = around, float("inf")
        for s in range(lo, max(lo + 1, hi - frame), frame // 2):
            energy = float(np.mean(audio[s : s + frame] ** 2))
            if energy < best_energy:
                best, best_energy = s + frame // 2, energy
        return best

    def _refine_boundary(self, audio: np.ndarray, around: int) -> int:
        """Pin the switch: 1.5 s strides over ±4 s, Hebrew vs English, then
        snap the estimated flip to the nearest quiet moment."""
        lid = self._lid_engine()
        span = 4 * SAMPLE_RATE
        sub = int(1.5 * SAMPLE_RATE)
        hop = sub // 2
        lo = max(0, around - span)
        hi = min(len(audio), around + span)
        centers: list[tuple[int, bool]] = []
        for s in range(lo, max(lo + 1, hi - sub + 1), hop):
            _top, probs = lid.detect_language_scores(audio[s : s + sub])
            centers.append((s + sub // 2, probs.get("he", 0.0) >= probs.get("en", 0.0)))
        if centers:
            first = centers[0][1]
            for i in range(1, len(centers)):
                if centers[i][1] != first:
                    est = (centers[i - 1][0] + centers[i][0]) // 2
                    return self._quiet_point(audio, est, radius_s=1.0)
        return self._quiet_point(audio, around)

    def _transcribe_mixed(
        self,
        audio: np.ndarray,
        runs: list[list],
        hotwords: str | None,
        initial_prompt: str | None,
    ) -> TranscriptionResult:
        """Each language segment goes to its own engine (code-switching)."""
        bounds = [0]
        for run in runs[:-1]:
            bounds.append(self._refine_boundary(audio, run[1]))
        bounds.append(len(audio))
        log.info(
            "Code-switched clip: %s",
            ", ".join(f"{(e - s) / SAMPLE_RATE:.0f}s {lang}" for s, e, lang in runs),
        )
        texts: list[str] = []
        durations: dict[str, float] = {}
        for i, (_s, _e, lang) in enumerate(runs):
            seg = audio[bounds[i] : bounds[i + 1]]
            engine = self._get_engine(self.engine_key_for(lang))
            result = engine.transcribe(
                seg, language=lang, hotwords=hotwords, initial_prompt=initial_prompt
            )
            if result.text.strip():
                texts.append(result.text.strip())
            durations[lang] = durations.get(lang, 0.0) + len(seg) / SAMPLE_RATE
        dominant = max(durations, key=durations.get) if durations else runs[0][2]
        return TranscriptionResult(text=" ".join(texts), language=dominant)

    def transcribe(
        self,
        audio: np.ndarray,
        hotwords: str | None = None,
        initial_prompt: str | None = None,
    ) -> TranscriptionResult:
        with self._lock:
            mode = self.settings.language_mode
            mixed = False
            if mode == "auto":
                language, mixed = self._detect(audio)
            else:
                language = mode
            if mixed:
                runs = self._window_runs(audio)
                if 1 < len(runs) <= MAX_SEGMENTS and len({r[2] for r in runs}) > 1:
                    return self._transcribe_mixed(audio, runs, hotwords, initial_prompt)
                if runs:
                    # The per-window pass looked closer than the whole-clip
                    # score; believe it rather than forcing one language.
                    language = runs[0][2]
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
