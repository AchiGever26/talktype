"""First-run wizard: pick languages -> download models -> mic test -> hotkey tutorial."""

import dataclasses
import logging

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from talktype import audio, model_manager

log = logging.getLogger(__name__)


class _DownloadThread(QThread):
    progress_text = Signal(str)
    done = Signal(bool, str)

    def __init__(self, keys: list[str]):
        super().__init__()
        self.keys = keys

    def run(self) -> None:
        try:
            for i, key in enumerate(self.keys, 1):
                self.progress_text.emit(f"Downloading model {i}/{len(self.keys)}: {key}…")
                model_manager.download_model(key)
            self.done.emit(True, "")
        except Exception as exc:
            log.exception("Onboarding download failed")
            self.done.emit(False, str(exc))


class LanguagePage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Welcome to TalkType")
        self.setSubTitle(
            "Which languages will you dictate in? TalkType downloads the best free "
            "speech model for each one — everything runs on this PC."
        )
        layout = QVBoxLayout(self)
        self.english = QCheckBox("English — NVIDIA Parakeet (fastest, most accurate) · ~640 MB")
        self.english.setChecked(True)
        self.hebrew = QCheckBox("עברית Hebrew — ivrit.ai Whisper (best free Hebrew) · ~1.6 GB")
        self.other = QCheckBox("Other languages — Whisper multilingual (99 languages) · ~145 MB")
        layout.addWidget(self.english)
        layout.addWidget(self.hebrew)
        layout.addWidget(self.other)
        layout.addStretch()

    def model_keys(self) -> list[str]:
        keys = []
        if self.english.isChecked():
            keys.append("parakeet")
        if self.hebrew.isChecked():
            keys.append("ivrit")
        if self.other.isChecked() or not keys:
            keys.append("base")
        if self.english.isChecked() and self.hebrew.isChecked():
            keys.append("base")  # language-ID model for auto-detect
        return list(dict.fromkeys(keys))

    def enabled_languages(self) -> list[str]:
        langs = []
        if self.english.isChecked():
            langs.append("en")
        if self.hebrew.isChecked():
            langs.append("he")
        if self.other.isChecked() or not langs:
            langs.append("*")
        return langs


class DownloadPage(QWizardPage):
    def __init__(self, language_page: LanguagePage):
        super().__init__()
        self.language_page = language_page
        self.setTitle("Downloading speech models")
        self.setSubTitle("This is a one-time download. TalkType works fully offline afterwards.")
        layout = QVBoxLayout(self)
        self.status = QLabel("Preparing…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        layout.addWidget(self.bar)
        self.retry_btn = QPushButton("Retry download")
        self.retry_btn.hide()
        self.retry_btn.clicked.connect(self._start_download)
        layout.addWidget(self.retry_btn)
        layout.addStretch()
        self._thread: _DownloadThread | None = None
        self._complete = False

    def initializePage(self) -> None:
        self._start_download()

    def _start_download(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        keys = [k for k in self.language_page.model_keys() if not model_manager.is_downloaded(k)]
        if not keys:
            self._finish(True, "")
            return
        self.retry_btn.hide()
        self._complete = False
        self.completeChanged.emit()
        self.bar.setRange(0, 0)
        self.status.setText("Starting download…")
        self._thread = _DownloadThread(keys)
        self._thread.progress_text.connect(self.status.setText)
        self._thread.done.connect(self._finish)
        self._thread.start()

    def _finish(self, ok: bool, error: str) -> None:
        self._complete = ok
        self.bar.setRange(0, 1)
        self.bar.setValue(1 if ok else 0)
        self.status.setText(
            "All models ready!" if ok else f"Download failed: {error}"
        )
        self.retry_btn.setVisible(not ok)
        self.completeChanged.emit()

    def isComplete(self) -> bool:
        return self._complete


class MicPage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle("Microphone check")
        self.setSubTitle("Speak — the bar should move.")
        layout = QVBoxLayout(self)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        layout.addWidget(self.bar)
        layout.addStretch()
        self._recorder = None
        self._level = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(lambda: self.bar.setValue(int(min(1.0, self._level * 12) * 100)))

    def initializePage(self) -> None:
        try:
            self._recorder = audio.Recorder(level_callback=self._on_level)
            self._recorder.start(None, 60)
            self._timer.start(66)
        except Exception:
            log.exception("Mic test failed to start")
            self.setSubTitle("Could not open the microphone — check Windows privacy settings.")

    def _on_level(self, rms: float) -> None:
        self._level = rms

    def cleanupPage(self) -> None:
        self._stop()

    def validatePage(self) -> bool:
        self._stop()
        return True

    def _stop(self) -> None:
        self._timer.stop()
        if self._recorder is not None:
            self._recorder.cancel()
            self._recorder = None


class TryItPage(QWizardPage):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setTitle("Try it!")
        layout = QVBoxLayout(self)
        self.info = QLabel()
        layout.addWidget(self.info)
        box = QTextEdit()
        box.setPlaceholderText("Click here, then hold the hotkey and speak…")
        layout.addWidget(box)

    def initializePage(self) -> None:
        hotkey = self.controller.settings.hotkey.replace("cmd", "Win").replace("ctrl", "Ctrl")
        self.info.setText(
            f"<b>Hold {hotkey}</b> and speak, then release — your words appear at the cursor.<br>"
            f"Tap it quickly to toggle instead. Press <b>Esc</b> to cancel.<br><br>"
            "The first dictation loads the model and takes a few extra seconds.<br><br>"
            "<i>How text is inserted:</i> TalkType briefly uses the clipboard to paste, then<br>"
            "puts your copied content right back — and its dictations are kept out of the<br>"
            "Windows clipboard history (Win+V). Prefer zero clipboard use? Switch to<br>"
            "\"Type character-by-character\" in Settings &gt; General."
        )


class OnboardingWizard(QWizard):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle("TalkType Setup")
        self.resize(560, 420)
        self.language_page = LanguagePage()
        self.addPage(self.language_page)
        self.addPage(DownloadPage(self.language_page))
        self.addPage(MicPage())
        self.addPage(TryItPage(controller))
        self.finished.connect(self._on_finished)

    def _on_finished(self, result: int) -> None:
        if result != QWizard.DialogCode.Accepted:
            return  # cancelled — show the wizard again next launch
        langs = self.language_page.enabled_languages()
        enabled = [lang for lang in langs if lang != "*"] or ["en"]
        new_settings = dataclasses.replace(
            self.controller.settings,
            onboarding_done=True,
            enabled_languages=enabled,
            language_mode="auto" if len(enabled) > 1 or "*" in langs else enabled[0],
        )
        self.controller.apply_settings(new_settings)
