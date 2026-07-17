"""Application wiring and the DictationController state machine.

States: IDLE -> RECORDING -> TRANSCRIBING -> (inject) -> IDLE
Esc cancels from RECORDING or TRANSCRIBING.
All external events (hotkeys, audio levels, worker results) are marshalled onto
the Qt main thread via signals.
"""

import logging
import sys
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication

from talktype import config, inject, winutil
from talktype.audio import Recorder
from talktype.dictionary import Dictionary
from talktype.engines.base import TranscriptionResult
from talktype.engines.language_router import LanguageRouter
from talktype.history import History
from talktype.hotkeys import HotkeyListener
from talktype.pipeline import Pipeline
from talktype.snippets import Snippets
from talktype.transcriber import Transcriber
from talktype.ui.flash import OsdFlash
from talktype.ui.indicator import RecordingIndicator
from talktype.ui.tray import Tray

log = logging.getLogger(__name__)

IDLE, RECORDING, TRANSCRIBING = "idle", "recording", "transcribing"


class DictationController(QObject):
    # Cross-thread signals (worker/hotkey threads -> Qt main thread).
    _sig_start = Signal()
    _sig_stop = Signal()
    _sig_toggle = Signal()
    _sig_cancel = Signal()
    _sig_result = Signal(object, float, str, str)  # result, duration_s, app_name, window_title
    _sig_error = Signal(str)
    _sig_level = Signal(float)
    _sig_cycle_language = Signal()

    def __init__(self, settings: config.Settings):
        super().__init__()
        self.settings = settings
        self.state = IDLE
        self._record_started_at = 0.0
        self._target_app = ""
        self._target_title = ""

        self.dictionary = Dictionary()
        self.snippets = Snippets()
        self.pipeline = Pipeline(settings, self.dictionary, self.snippets)
        self.router = LanguageRouter(settings)
        self.transcriber = Transcriber(self.router)
        self.history = History() if settings.history_enabled else None

        self.recorder = Recorder(level_callback=self._sig_level.emit)
        self.indicator = RecordingIndicator()
        self.tray = Tray()

        self.flash = OsdFlash()

        self.hotkeys = HotkeyListener(
            on_press_start=self._sig_start.emit,
            on_release_stop=self._sig_stop.emit,
            on_tap_toggle=self._sig_toggle.emit,
            on_cancel=self._sig_cancel.emit,
            is_active=lambda: self.state != IDLE,
            on_language_switch=self._sig_cycle_language.emit,
        )
        self.hotkeys.configure(settings.hotkey, settings.hotkey_mode, settings.language_hotkey)

        self._sig_start.connect(self.start_recording, Qt.QueuedConnection)
        self._sig_stop.connect(self.stop_and_transcribe, Qt.QueuedConnection)
        self._sig_toggle.connect(self.toggle, Qt.QueuedConnection)
        self._sig_cancel.connect(self.cancel, Qt.QueuedConnection)
        self._sig_result.connect(self._on_result, Qt.QueuedConnection)
        self._sig_error.connect(self._on_error, Qt.QueuedConnection)
        self._sig_level.connect(self.indicator.set_level, Qt.QueuedConnection)
        self._sig_cycle_language.connect(self.cycle_language, Qt.QueuedConnection)

        self.tray.toggle_requested.connect(self.toggle)
        self.tray.quit_requested.connect(QApplication.instance().quit)
        self.tray.language_selected.connect(self.set_language)
        self._sync_tray_language()

    def start(self) -> None:
        self.tray.show()
        self.hotkeys.start()
        self.transcriber.preload()
        if self.history and self.settings.history_retention_days > 0:
            QTimer.singleShot(5000, lambda: self.history.prune(self.settings.history_retention_days))

    # --- state transitions (all run on the Qt main thread) ---

    def toggle(self) -> None:
        if self.state == IDLE:
            self.start_recording()
        elif self.state == RECORDING:
            self.stop_and_transcribe()

    def start_recording(self) -> None:
        if self.state != IDLE:
            return
        self._target_app = winutil.foreground_app_name()
        self._target_title = winutil.foreground_window_title()
        try:
            self.recorder.start(
                self.settings.input_device, self.settings.max_recording_seconds
            )
        except Exception as exc:
            log.exception("Could not open microphone")
            self.tray.toast("TalkType", f"Could not open microphone: {exc}", error=True)
            return
        self.state = RECORDING
        self._record_started_at = time.monotonic()
        self.tray.set_state("recording")
        if self.settings.show_indicator:
            self.indicator.show_recording()

    def stop_and_transcribe(self) -> None:
        if self.state != RECORDING:
            return
        audio = self.recorder.stop()
        duration = time.monotonic() - self._record_started_at
        self.state = TRANSCRIBING
        self.tray.set_state("processing")
        if self.settings.show_indicator:
            self.indicator.show_processing()

        app_name = self._target_app
        window_title = self._target_title

        self.transcriber.submit(
            audio,
            hotwords=self.pipeline.hotwords() or None,
            initial_prompt=self.pipeline.initial_prompt() or None,
            on_result=lambda res: self._sig_result.emit(res, duration, app_name, window_title),
            on_error=lambda exc: self._sig_error.emit(str(exc)),
        )

    def cancel(self) -> None:
        if self.state == RECORDING:
            self.recorder.cancel()
        elif self.state == TRANSCRIBING:
            self.transcriber.cancel()
        else:
            return
        self._back_to_idle()
        log.info("Dictation cancelled")

    def _back_to_idle(self) -> None:
        self.state = IDLE
        self.tray.set_state("idle")
        self.indicator.hide_indicator()

    def _on_result(
        self, result: TranscriptionResult, duration_s: float, app_name: str, window_title: str
    ) -> None:
        if self.state != TRANSCRIBING:
            return  # cancelled meanwhile
        raw = result.text
        final = self.pipeline.process(raw, result.language, app_name, window_title)
        log.info("Transcribed (%s, %.1fs): %r", result.language, duration_s, final[:120])

        if final:
            ok = inject.inject(
                final,
                method=self.settings.injection_method,
                paste_delay_ms=self.settings.paste_delay_ms,
            )
            if not ok:
                self.tray.toast(
                    "TalkType", "Couldn't type into this window — text copied to clipboard."
                )
        else:
            self.tray.toast("TalkType", "Didn't catch that — nothing was transcribed.")

        if self.history and self.settings.history_enabled and final:
            try:
                self.history.add(
                    app_name, result.language, int(duration_s * 1000), raw, final
                )
            except Exception:
                log.exception("Failed to write history")
        self._back_to_idle()

    def _on_error(self, message: str) -> None:
        if self.state != TRANSCRIBING:
            return
        self._back_to_idle()
        if "too short" not in message.lower():
            self.tray.set_state("error")
            self.tray.toast("TalkType", f"Transcription failed: {message}", error=True)
            QTimer.singleShot(3000, lambda: self.tray.set_state("idle"))

    # --- quick language switching ---

    def _language_choices(self) -> list[str]:
        """Auto + the user's enabled languages (auto only makes sense with >1)."""
        enabled = list(dict.fromkeys(self.settings.enabled_languages)) or ["en"]
        return (["auto"] if len(enabled) > 1 else []) + enabled

    def _sync_tray_language(self) -> None:
        self.tray.set_language_choices(self._language_choices(), self.settings.language_mode)
        self.tray.set_language(self.settings.language_mode)

    def set_language(self, code: str, show_flash: bool = True) -> None:
        import dataclasses

        from talktype import languages

        if code != self.settings.language_mode:
            self.apply_settings(dataclasses.replace(self.settings, language_mode=code))
        if show_flash:
            self.flash.flash(f"🎙 {languages.label_for(code)}")

    def cycle_language(self) -> None:
        choices = self._language_choices()
        if len(choices) < 2:
            return
        try:
            i = choices.index(self.settings.language_mode)
        except ValueError:
            i = -1
        self.set_language(choices[(i + 1) % len(choices)])

    # --- settings hot-reload ---

    def apply_settings(self, new_settings: config.Settings) -> None:
        old = self.settings
        self.settings = new_settings
        self.pipeline.settings = new_settings
        self.router.update_settings(new_settings)
        if (old.hotkey, old.hotkey_mode, old.language_hotkey) != (
            new_settings.hotkey,
            new_settings.hotkey_mode,
            new_settings.language_hotkey,
        ):
            self.hotkeys.configure(
                new_settings.hotkey, new_settings.hotkey_mode, new_settings.language_hotkey
            )
        if (old.language_mode, old.enabled_languages) != (
            new_settings.language_mode,
            new_settings.enabled_languages,
        ):
            self._sync_tray_language()
        if new_settings.history_enabled and self.history is None:
            self.history = History()
        if old.launch_at_startup != new_settings.launch_at_startup:
            try:
                winutil.set_launch_at_startup(new_settings.launch_at_startup)
            except Exception:
                log.exception("Failed to update startup registration")
        config.save(new_settings)


def run_app() -> int:
    from PySide6.QtGui import QIcon

    from talktype import paths

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("TalkType")
    icon_path = paths.assets_dir() / "icon.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    settings = config.load()
    controller = DictationController(settings)

    from talktype.ui.settings_window import SettingsWindow

    settings_window = SettingsWindow(controller)
    controller.tray.settings_requested.connect(settings_window.show_and_raise)
    controller.tray.history_requested.connect(settings_window.show_history_tab)

    controller.start()

    if not settings.onboarding_done:
        from talktype.ui.onboarding import OnboardingWizard

        wizard = OnboardingWizard(controller)
        wizard.show()

    return app.exec()
