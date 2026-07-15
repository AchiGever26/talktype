"""NVIDIA Parakeet TDT 0.6b-v3 via onnx-asr (ONNX Runtime, int8 on CPU).

Fastest and most accurate engine for English (plus 24 other European languages).
No Hebrew support — the router sends Hebrew to the ivrit.ai Whisper engine.
"""

import logging

import numpy as np

from talktype import paths
from talktype.engines.base import Engine, TranscriptionResult

log = logging.getLogger(__name__)

PARAKEET_MODEL_ID = "nemo-parakeet-tdt-0.6b-v3"

# Languages Parakeet TDT v3 supports (ISO 639-1).
PARAKEET_LANGUAGES = {
    "bg", "hr", "cs", "da", "nl", "en", "et", "fi", "fr", "de", "el", "hu",
    "it", "lv", "lt", "mt", "pl", "pt", "ro", "sk", "sl", "es", "sv", "ru", "uk",
}


class ParakeetEngine(Engine):
    name = "parakeet"

    def __init__(self, quantization: str = "int8"):
        import onnx_asr

        log.info("Loading Parakeet TDT 0.6b-v3 (%s)", quantization)
        self.model = onnx_asr.load_model(
            PARAKEET_MODEL_ID,
            path=str(paths.models_dir() / PARAKEET_MODEL_ID),
            quantization=quantization,
        )

    def transcribe(
        self,
        audio: np.ndarray,
        language: str | None = None,
        hotwords: str | None = None,
        initial_prompt: str | None = None,
    ) -> TranscriptionResult:
        # Parakeet has no prompt/hotword biasing; dictionary corrections happen
        # in the post-processing replacement pass instead.
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        text = self.model.recognize(audio, sample_rate=16000)
        if not isinstance(text, str):
            text = getattr(text, "text", str(text))
        return TranscriptionResult(text=text.strip(), language=language or "en")

    def unload(self) -> None:
        self.model = None
