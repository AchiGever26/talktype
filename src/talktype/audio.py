"""Microphone capture via sounddevice (WASAPI). 16 kHz mono float32 for the engines."""

import logging
import threading

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000


def list_input_devices() -> list[str]:
    """Names of available input devices (deduplicated, default host API first)."""
    names: list[str] = []
    try:
        for dev in sd.query_devices():
            if dev["max_input_channels"] > 0 and dev["name"] not in names:
                names.append(dev["name"])
    except Exception:
        log.exception("Failed to enumerate audio devices")
    return names


def resolve_device(name: str | None) -> int | None:
    """Map a stored device name back to an index; None = system default."""
    if not name:
        return None
    try:
        for i, dev in enumerate(sd.query_devices()):
            if dev["max_input_channels"] > 0 and dev["name"] == name:
                return i
    except Exception:
        log.exception("Failed to resolve audio device %r", name)
    return None


class Recorder:
    """Opens the input stream only while recording (keeps the mic indicator honest)."""

    def __init__(self, level_callback=None, max_reached_callback=None):
        self._stream: sd.InputStream | None = None
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._level_callback = level_callback
        self._max_reached_callback = max_reached_callback
        self._max_notified = False
        self.max_samples = SAMPLE_RATE * 300

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self, device_name: str | None = None, max_seconds: int = 300) -> None:
        if self._stream is not None:
            return
        self.max_samples = SAMPLE_RATE * max_seconds
        self._max_notified = False
        with self._lock:
            self._chunks = []
        self._stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            device=resolve_device(device_name),
            callback=self._callback,
        )
        self._stream.start()

    def _callback(self, indata, frames, time_info, status) -> None:
        if status:
            log.debug("Audio status: %s", status)
        notify_max = False
        with self._lock:
            total = sum(len(c) for c in self._chunks)
            if total < self.max_samples:
                self._chunks.append(indata[:, 0].copy())
            elif not self._max_notified:
                self._max_notified = True
                notify_max = True
        if notify_max and self._max_reached_callback is not None:
            self._max_reached_callback()
        if self._level_callback is not None:
            rms = float(np.sqrt(np.mean(np.square(indata))))
            self._level_callback(rms)

    def stop(self) -> np.ndarray:
        """Stop and return the recording as a 1-D float32 array at 16 kHz."""
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                log.exception("Error closing audio stream")
            self._stream = None
        with self._lock:
            chunks, self._chunks = self._chunks, []
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks)

    def cancel(self) -> None:
        self.stop()
