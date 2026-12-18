"""Short feedback sounds, synthesized at import time (no asset files).

Distinct cues: start (rising), hands-free start (double rising blip),
stop (falling), cancel (low buzz). Played non-blocking via sounddevice.
"""

import logging

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

_RATE = 44100


def _tone(freq: float, ms: int, volume: float = 0.18) -> np.ndarray:
    n = int(_RATE * ms / 1000)
    t = np.arange(n) / _RATE
    wave = np.sin(2 * np.pi * freq * t)
    # Quick fade in/out to avoid clicks.
    fade = min(n // 4, int(_RATE * 0.008))
    env = np.ones(n)
    env[:fade] = np.linspace(0, 1, fade)
    env[-fade:] = np.linspace(1, 0, fade)
    return (wave * env * volume).astype(np.float32)


def _silence(ms: int) -> np.ndarray:
    return np.zeros(int(_RATE * ms / 1000), dtype=np.float32)


_SOUNDS: dict[str, np.ndarray] = {
    "start": np.concatenate([_tone(660, 70), _tone(880, 90)]),
    "handsfree": np.concatenate(
        [_tone(660, 60), _silence(40), _tone(660, 60), _tone(880, 90)]
    ),
    "stop": np.concatenate([_tone(880, 70), _tone(587, 90)]),
    "cancel": _tone(220, 140, volume=0.15),
}


def play(kind: str) -> None:
    data = _SOUNDS.get(kind)
    if data is None:
        return
    try:
        sd.play(data, samplerate=_RATE, blocking=False)
    except Exception:
        log.debug("Could not play %s sound", kind, exc_info=True)
