"""Engine interface: audio in, (text, language) out."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import numpy as np


@dataclass
class TranscriptionResult:
    text: str
    language: str  # ISO 639-1 code, e.g. "en", "he"


class Engine(ABC):
    """A loaded speech-to-text model. Implementations own their model lifecycle."""

    name: str = "base"

    @abstractmethod
    def transcribe(
        self,
        audio: np.ndarray,
        language: str | None = None,
        hotwords: str | None = None,
        initial_prompt: str | None = None,
    ) -> TranscriptionResult:
        """Transcribe 16 kHz mono float32 audio. language=None lets the engine detect."""

    def unload(self) -> None:  # noqa: B027 — optional hook, default no-op
        """Release model memory. Default: nothing."""
