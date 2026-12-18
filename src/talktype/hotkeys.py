"""Global hotkey listener (pynput low-level hook).

One hotkey, two behaviors (Wispr-style):
- hold it longer than TAP_THRESHOLD -> push-to-talk (release stops)
- tap it quickly -> toggle (tap again to stop)
Esc cancels, but only while a dictation is active.
"""

import logging
import threading
import time
from collections.abc import Callable

from pynput import keyboard

log = logging.getLogger(__name__)

TAP_THRESHOLD = 0.25  # seconds

# Friendly names for the settings UI <-> pynput keys.
_KEY_ALIASES = {
    "ctrl": keyboard.Key.ctrl_l,
    "ctrl_r": keyboard.Key.ctrl_r,
    "alt": keyboard.Key.alt_l,
    "alt_r": keyboard.Key.alt_gr,
    "shift": keyboard.Key.shift,
    "shift_r": keyboard.Key.shift_r,
    "cmd": keyboard.Key.cmd,  # Windows key
    "win": keyboard.Key.cmd,
    "space": keyboard.Key.space,
    "f1": keyboard.Key.f1, "f2": keyboard.Key.f2, "f3": keyboard.Key.f3,
    "f4": keyboard.Key.f4, "f5": keyboard.Key.f5, "f6": keyboard.Key.f6,
    "f7": keyboard.Key.f7, "f8": keyboard.Key.f8, "f9": keyboard.Key.f9,
    "f10": keyboard.Key.f10, "f11": keyboard.Key.f11, "f12": keyboard.Key.f12,
    "capslock": keyboard.Key.caps_lock,
}

# Keys that count as "the same key" regardless of left/right variant.
_CANONICAL = {
    keyboard.Key.ctrl_r: keyboard.Key.ctrl_l,
    keyboard.Key.ctrl: keyboard.Key.ctrl_l,
    keyboard.Key.shift_r: keyboard.Key.shift,
    keyboard.Key.alt_r: keyboard.Key.alt_l,
    keyboard.Key.alt: keyboard.Key.alt_l,
    keyboard.Key.cmd_r: keyboard.Key.cmd,
}


def parse_combo(combo: str) -> set:
    """'ctrl+cmd' -> {Key.ctrl_l, Key.cmd}. Single characters become KeyCode."""
    keys = set()
    for part in combo.lower().split("+"):
        part = part.strip()
        if not part:
            continue
        if part in _KEY_ALIASES:
            keys.add(_KEY_ALIASES[part])
        elif len(part) == 1:
            keys.add(keyboard.KeyCode.from_char(part))
        else:
            log.warning("Unknown key %r in hotkey combo", part)
    return keys


def _canonical(key):
    if isinstance(key, keyboard.KeyCode):
        # With Ctrl held, Windows reports letters as control chars ('l' -> '\x0c'),
        # so prefer the virtual-key code for letters and digits.
        vk = getattr(key, "vk", None)
        if vk is not None and (0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39):
            return keyboard.KeyCode.from_char(chr(vk).lower())
        if key.char:
            return keyboard.KeyCode.from_char(key.char.lower())
    return _CANONICAL.get(key, key)


class HotkeyListener:
    """Emits callbacks from the listener thread; the controller marshals to Qt."""

    def __init__(
        self,
        on_press_start: Callable[[], None],
        on_release_stop: Callable[[], None],
        on_tap_toggle: Callable[[], None],
        on_cancel: Callable[[], None],
        is_active: Callable[[], bool],
        on_language_switch: Callable[[], None] | None = None,
        on_repaste: Callable[[], None] | None = None,
    ):
        self.on_press_start = on_press_start
        self.on_release_stop = on_release_stop
        self.on_tap_toggle = on_tap_toggle
        self.on_cancel = on_cancel
        self.is_active = is_active
        self.on_language_switch = on_language_switch
        self.on_repaste = on_repaste

        self.combo: set = set()
        self.mode = "hold"
        self.lang_combo: set = set()
        self._lang_fired = False
        self.repaste_combo: set = set()
        self._repaste_fired = False
        self._down: set = set()
        self._combo_down_at: float | None = None
        self._started_by_hold = False
        self._lock = threading.Lock()
        self._listener: keyboard.Listener | None = None

    def configure(
        self, combo: str, mode: str, language_combo: str = "", repaste_combo: str = ""
    ) -> None:
        with self._lock:
            self.combo = parse_combo(combo)
            self.mode = mode
            self.lang_combo = parse_combo(language_combo) if language_combo else set()
            self.repaste_combo = parse_combo(repaste_combo) if repaste_combo else set()
        log.info(
            "Hotkey set to %r (%s mode), language switch %r, repaste %r",
            combo, mode, language_combo, repaste_combo,
        )

    def start(self) -> None:
        self._listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener:
            self._listener.stop()
            self._listener = None

    def _combo_satisfied(self) -> bool:
        return bool(self.combo) and self.combo.issubset(self._down)

    def _on_press(self, key) -> None:
        key = _canonical(key)
        if key == keyboard.Key.esc and self.is_active():
            self.on_cancel()
            return
        with self._lock:
            if key in self._down:
                return  # auto-repeat
            self._down.add(key)
            if (
                self.lang_combo
                and self.on_language_switch is not None
                and self.lang_combo.issubset(self._down)
                and not self._lang_fired
            ):
                self._lang_fired = True
                self.on_language_switch()
                return
            if (
                self.repaste_combo
                and self.on_repaste is not None
                and self.repaste_combo.issubset(self._down)
                and not self._repaste_fired
            ):
                self._repaste_fired = True
                self.on_repaste()
                return
            if self._combo_satisfied() and self._combo_down_at is None:
                self._combo_down_at = time.monotonic()
                if self.mode == "hold":
                    self._started_by_hold = self.is_active() is False
                    if self._started_by_hold:
                        self.on_press_start()
                else:
                    self.on_tap_toggle()

    def _on_release(self, key) -> None:
        key = _canonical(key)
        with self._lock:
            self._down.discard(key)
            if self._lang_fired and not self.lang_combo.issubset(self._down):
                self._lang_fired = False
            if self._repaste_fired and not self.repaste_combo.issubset(self._down):
                self._repaste_fired = False
            if self._combo_down_at is not None and not self._combo_satisfied():
                held_for = time.monotonic() - self._combo_down_at
                self._combo_down_at = None
                if self.mode == "hold":
                    if self._started_by_hold:
                        self._started_by_hold = False
                        if held_for >= TAP_THRESHOLD:
                            self.on_release_stop()
                        # else: quick tap started it — leave it running (toggle
                        # semantics); the next tap stops it below.
                    elif self.is_active():
                        # Combo pressed while a tap-started recording was running:
                        # treat as the stopping tap.
                        self.on_tap_toggle()
