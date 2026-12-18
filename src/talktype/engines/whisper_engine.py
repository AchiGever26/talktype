"""faster-whisper engine. Used for the multilingual fallback, Hebrew (ivrit.ai
fine-tune), and language identification."""

import logging

import numpy as np

from talktype import paths
from talktype.engines.base import Engine, TranscriptionResult

log = logging.getLogger(__name__)

# ivrit.ai's Hebrew fine-tune of Whisper large-v3-turbo, CTranslate2 format.
IVRIT_MODEL_ID = "ivrit-ai/whisper-large-v3-turbo-ct2"


class WhisperEngine(Engine):
    def __init__(self, model_id: str, device: str = "cpu", name: str = "whisper"):
        from faster_whisper import WhisperModel

        self.name = name
        self.model_id = model_id
        compute_type = "int8" if device == "cpu" else "float16"
        log.info("Loading %s model %s on %s", name, model_id, device)
        self.model = WhisperModel(
            model_id,
            device=device,
            compute_type=compute_type,
            download_root=str(paths.models_dir()),
        )

    def transcribe(
        self,
        audio: np.ndarray,
        language: str | None = None,
        hotwords: str | None = None,
        initial_prompt: str | None = None,
    ) -> TranscriptionResult:
        segments, info = self.model.transcribe(
            audio,
            language=language,
            hotwords=hotwords or None,
            initial_prompt=initial_prompt or None,
            vad_filter=True,
            beam_size=1,
            condition_on_previous_text=False,
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return TranscriptionResult(text=text, language=info.language or (language or "en"))

    def detect_language(self, audio: np.ndarray) -> str:
        """Cheap language-ID pass (uses only the first 30 s window)."""
        return self.detect_language_scores(audio)[0]

    def detect_language_scores(self, audio: np.ndarray) -> tuple[str, dict[str, float]]:
        """Top language plus the probability of every candidate language."""
        try:
            lang, prob, scores = self.model.detect_language(audio)
            log.debug("Detected language %s (p=%.2f)", lang, prob)
            return lang, dict(scores or [])
        except AttributeError:
            # Older faster-whisper: fall back to a metadata-only transcribe call.
            _segments, info = self.model.transcribe(audio[: 16000 * 10], beam_size=1)
            return info.language, {}

    def unload(self) -> None:
        self.model = None
