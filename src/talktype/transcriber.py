"""Transcription worker thread. Owns the engines (loaded once, kept warm) and runs
transcribe + post-processing off the UI thread."""

import logging
import queue
import threading
from collections.abc import Callable

import numpy as np

from talktype.engines.base import TranscriptionResult
from talktype.engines.language_router import LanguageRouter

log = logging.getLogger(__name__)

MIN_AUDIO_SECONDS = 0.3


class Transcriber:
    """Single long-lived worker thread; jobs are (audio, callbacks)."""

    def __init__(self, router: LanguageRouter):
        self.router = router
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True, name="transcriber")
        self._cancelled = threading.Event()
        self._thread.start()

    def preload(self, done: Callable[[Exception | None], None] | None = None) -> None:
        def job():
            try:
                self.router.preload()
                if done:
                    done(None)
            except Exception as exc:
                log.exception("Engine preload failed")
                if done:
                    done(exc)

        self._queue.put(job)

    def unload(self) -> None:
        """Queue a model unload on the worker thread (idle memory release)."""

        def job():
            self.router.unload_all()

        self._queue.put(job)

    def submit(
        self,
        audio: np.ndarray,
        hotwords: str | None,
        initial_prompt: str | None,
        on_result: Callable[[TranscriptionResult], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        self._cancelled.clear()

        def job():
            if self._cancelled.is_set():
                return
            if len(audio) < 16000 * MIN_AUDIO_SECONDS:
                log.info("Recording too short (%.2fs); ignoring", len(audio) / 16000)
                on_error(ValueError("Recording too short"))
                return
            try:
                result = self.router.transcribe(
                    audio, hotwords=hotwords, initial_prompt=initial_prompt
                )
            except Exception as exc:
                log.exception("Transcription failed")
                on_error(exc)
                return
            if self._cancelled.is_set():
                log.info("Result discarded (cancelled)")
                return
            on_result(result)

        self._queue.put(job)

    def cancel(self) -> None:
        """Discard the in-flight result (the model call itself can't be interrupted)."""
        self._cancelled.set()

    def _run(self) -> None:
        while True:
            job = self._queue.get()
            try:
                job()
            except Exception:
                log.exception("Transcriber job crashed")
