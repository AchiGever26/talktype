"""Tabbed settings window. Changes apply immediately (hot-reload) via
controller.apply_settings, which also persists to disk."""

import dataclasses
import logging

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from talktype import __version__, audio, cleanup_llm, model_manager
from talktype.dictionary import DictEntry
from talktype.snippets import Snippet
from talktype.ui.history_view import HistoryView
from talktype.ui.hotkey_edit import HotkeyEdit

log = logging.getLogger(__name__)

from talktype.languages import LANGUAGES as LANGUAGE_CHOICES  # noqa: E402


class SignInThread(QThread):
    """Runs the ChatGPT browser sign-in off the UI thread."""

    finished_ok = Signal(str)  # account label
    failed = Signal(str)

    def run(self) -> None:
        try:
            from talktype import chatgpt_auth

            label = chatgpt_auth.sign_in()
            chatgpt_auth.pick_default_model(refresh=True)
            self.finished_ok.emit(label)
        except Exception as exc:
            log.exception("ChatGPT sign-in failed")
            self.failed.emit(str(exc))


class DownloadThread(QThread):
    finished_ok = Signal(str)
    failed = Signal(str, str)

    def __init__(self, key: str):
        super().__init__()
        self.key = key

    def run(self) -> None:
        try:
            model_manager.download_model(self.key)
            self.finished_ok.emit(self.key)
        except Exception as exc:
            log.exception("Model download failed")
            self.failed.emit(self.key, str(exc))


class SettingsWindow(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle("TalkType Settings")
        self.resize(720, 620)
        self._download_thread: DownloadThread | None = None

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        self.tabs.addTab(self._general_tab(), "General")
        self.tabs.addTab(self._language_tab(), "Languages && Models")
        self.tabs.addTab(self._cleanup_tab(), "Cleanup")
        self.tabs.addTab(self._dictionary_tab(), "Dictionary")
        self.tabs.addTab(self._snippets_tab(), "Snippets")
        self.history_view = HistoryView(controller)
        self.tabs.addTab(self.history_view, "History")
        self.tabs.addTab(self._stats_tab(), "Stats")
        self.tabs.addTab(self._about_tab(), "About")

    # ---- helpers ----

    @property
    def settings(self):
        return self.controller.settings

    def _apply(self, **changes) -> None:
        new_settings = dataclasses.replace(self.settings, **changes)
        self.controller.apply_settings(new_settings)

    # ---- tabs ----

    def _general_tab(self) -> QWidget:
        tab = QWidget()
        form = QFormLayout(tab)

        self.hotkey_edit = HotkeyEdit(self.settings.hotkey)
        self.hotkey_edit.combo_changed.connect(lambda c: self._apply(hotkey=c))
        form.addRow("Dictation hotkey:", self.hotkey_edit)
        form.addRow("", QLabel("Hold to talk, or tap quickly to toggle. Esc cancels."))

        mode = QComboBox()
        mode.addItem("Hold to talk (tap toggles)", "hold")
        mode.addItem("Toggle only", "toggle")
        mode.setCurrentIndex(0 if self.settings.hotkey_mode == "hold" else 1)
        mode.currentIndexChanged.connect(lambda i: self._apply(hotkey_mode=mode.itemData(i)))
        form.addRow("Hotkey mode:", mode)

        lang_hotkey = HotkeyEdit(self.settings.language_hotkey)
        lang_hotkey.combo_changed.connect(lambda c: self._apply(language_hotkey=c))
        form.addRow("Language switch hotkey:", lang_hotkey)
        form.addRow(
            "", QLabel("Cycles Auto-detect → your languages; shows the choice on screen.")
        )

        repaste = HotkeyEdit(self.settings.repaste_hotkey)
        repaste.combo_changed.connect(lambda c: self._apply(repaste_hotkey=c))
        form.addRow("Paste-again hotkey:", repaste)
        form.addRow(
            "", QLabel("Re-inserts your last dictation — handy when a paste didn't land.")
        )

        mic = QComboBox()
        mic.addItem("System default", None)
        for name in audio.list_input_devices():
            mic.addItem(name, name)
        if self.settings.input_device:
            idx = mic.findData(self.settings.input_device)
            if idx >= 0:
                mic.setCurrentIndex(idx)
        mic.currentIndexChanged.connect(lambda i: self._apply(input_device=mic.itemData(i)))
        form.addRow("Microphone:", mic)

        method = QComboBox()
        method.addItem("Paste (recommended)", "clipboard")
        method.addItem("Direct — clipboard untouched (pastes if a field can't)", "uia")
        method.addItem("Type character-by-character", "typing")
        method.setCurrentIndex(max(0, method.findData(self.settings.injection_method)))
        method.currentIndexChanged.connect(
            lambda i: self._apply(injection_method=method.itemData(i))
        )
        form.addRow("Insert text by:", method)

        pause_media = QCheckBox("Pause music/video while dictating (resumes after)")
        pause_media.setChecked(self.settings.pause_media)
        pause_media.toggled.connect(lambda v: self._apply(pause_media=v))
        form.addRow("", pause_media)

        mic_alerts = QCheckBox("Alert me about mic problems (silent mic, mic switched…)")
        mic_alerts.setChecked(self.settings.mic_alerts)
        mic_alerts.toggled.connect(lambda v: self._apply(mic_alerts=v))
        form.addRow("", mic_alerts)

        unload = QSpinBox()
        unload.setRange(0, 720)
        unload.setSpecialValueText("Never (always instant)")
        unload.setSuffix(" min")
        unload.setValue(self.settings.unload_after_minutes)
        unload.valueChanged.connect(lambda v: self._apply(unload_after_minutes=v))
        form.addRow("Free memory after idle:", unload)
        form.addRow(
            "",
            QLabel(
                "Releases the speech models (≈1.5 GB) after this long without dictating.\n"
                "They reload while you speak, so the first dictation after a break may\n"
                "take a few extra seconds."
            ),
        )

        indicator = QCheckBox("Show the on-screen recording indicator")
        indicator.setChecked(self.settings.show_indicator)
        indicator.toggled.connect(lambda v: self._apply(show_indicator=v))
        form.addRow("", indicator)

        startup = QCheckBox("Start TalkType when Windows starts")
        startup.setChecked(self.settings.launch_at_startup)
        startup.toggled.connect(lambda v: self._apply(launch_at_startup=v))
        form.addRow("", startup)

        history = QCheckBox("Keep a local history of dictations")
        history.setChecked(self.settings.history_enabled)
        history.toggled.connect(lambda v: self._apply(history_enabled=v))
        form.addRow("", history)

        retention = QSpinBox()
        retention.setRange(0, 3650)
        retention.setSpecialValueText("Forever")
        retention.setSuffix(" days")
        retention.setValue(self.settings.history_retention_days)
        retention.valueChanged.connect(lambda v: self._apply(history_retention_days=v))
        form.addRow("Keep history for:", retention)

        return tab

    def _language_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)

        form = QFormLayout()
        lang = self._lang_combo = QComboBox()
        for label, code in LANGUAGE_CHOICES:
            lang.addItem(label, code)
        idx = lang.findData(self.settings.language_mode)
        lang.setCurrentIndex(idx if idx >= 0 else 0)
        lang.currentIndexChanged.connect(lambda i: self._apply(language_mode=lang.itemData(i)))
        form.addRow("Dictation language:", lang)
        form.addRow(
            "",
            QLabel(
                "Auto-detect figures out the language of each dictation and routes it\n"
                "to the best engine: English → Parakeet, Hebrew → ivrit.ai, others → Whisper."
            ),
        )
        layout.addLayout(form)

        group = QGroupBox("Models on this PC")
        vbox = QVBoxLayout(group)
        self.model_table = QTableWidget(0, 4)
        self.model_table.setHorizontalHeaderLabels(["Model", "Languages", "Download", "Status"])
        self.model_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.model_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.model_table.setSelectionBehavior(QTableWidget.SelectRows)
        vbox.addWidget(self.model_table)

        buttons = QHBoxLayout()
        self.download_btn = QPushButton("Download selected")
        self.download_btn.clicked.connect(self._download_selected)
        delete_btn = QPushButton("Delete selected")
        delete_btn.clicked.connect(self._delete_selected_model)
        buttons.addWidget(self.download_btn)
        buttons.addWidget(delete_btn)
        buttons.addStretch()
        vbox.addLayout(buttons)
        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 0)
        self.download_progress.hide()
        vbox.addWidget(self.download_progress)
        layout.addWidget(group)

        self._refresh_model_table()
        return tab

    def _refresh_model_table(self) -> None:
        self.model_table.setRowCount(0)
        for info in model_manager.AVAILABLE_MODELS:
            row = self.model_table.rowCount()
            self.model_table.insertRow(row)
            self.model_table.setItem(row, 0, QTableWidgetItem(info.label))
            self.model_table.setItem(row, 1, QTableWidgetItem(info.languages))
            self.model_table.setItem(row, 2, QTableWidgetItem(info.approx_download))
            downloaded = model_manager.is_downloaded(info.key)
            size = model_manager.disk_usage(info.key)
            status = f"Installed ({size // 1_000_000} MB)" if downloaded else "Not downloaded"
            item = QTableWidgetItem(status)
            item.setData(Qt.UserRole, info.key)
            self.model_table.setItem(row, 3, item)

    def _selected_model_key(self) -> str | None:
        row = self.model_table.currentRow()
        if row < 0:
            return None
        return self.model_table.item(row, 3).data(Qt.UserRole)

    def _download_selected(self) -> None:
        key = self._selected_model_key()
        if not key or self._download_thread is not None:
            return
        self.download_btn.setEnabled(False)
        self.download_progress.show()
        self._download_thread = DownloadThread(key)
        self._download_thread.finished_ok.connect(self._download_done)
        self._download_thread.failed.connect(self._download_failed)
        self._download_thread.start()

    def _download_done(self, key: str) -> None:
        self._download_thread = None
        self.download_btn.setEnabled(True)
        self.download_progress.hide()
        self._refresh_model_table()

    def _download_failed(self, key: str, error: str) -> None:
        self._download_thread = None
        self.download_btn.setEnabled(True)
        self.download_progress.hide()
        QMessageBox.warning(self, "Download failed", f"Could not download {key}:\n{error}")

    def _delete_selected_model(self) -> None:
        key = self._selected_model_key()
        if key:
            model_manager.delete_model(key)
            self._refresh_model_table()

    def _cleanup_tab(self) -> QWidget:
        # Scrollable: the AI-rewrite group is tall and must not spill past its border.
        tab = QScrollArea()
        tab.setWidgetResizable(True)
        tab.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        tab.setWidget(inner)
        form = QFormLayout(inner)

        enabled = QCheckBox("Clean up transcriptions (recommended)")
        enabled.setChecked(self.settings.cleanup_enabled)
        enabled.toggled.connect(lambda v: self._apply(cleanup_enabled=v))
        form.addRow("", enabled)

        fillers = QCheckBox('Remove filler words ("um", "uh", "you know", "אה", "כאילו"…)')
        fillers.setChecked(self.settings.remove_fillers)
        fillers.toggled.connect(lambda v: self._apply(remove_fillers=v))
        form.addRow("", fillers)

        casing = QCheckBox("Fix sentence capitalization")
        casing.setChecked(self.settings.fix_casing)
        casing.toggled.connect(lambda v: self._apply(fix_casing=v))
        form.addRow("", casing)

        spoken = QCheckBox('Spoken punctuation ("new line", "question mark"…)')
        spoken.setChecked(self.settings.spoken_punctuation)
        spoken.toggled.connect(lambda v: self._apply(spoken_punctuation=v))
        form.addRow("", spoken)

        trailing = QComboBox()
        trailing.addItem("Keep trailing period", "keep")
        trailing.addItem("Remove trailing period", "strip")
        trailing.addItem("Smart (remove on short messages)", "smart")
        idx = trailing.findData(self.settings.trailing_period)
        trailing.setCurrentIndex(idx if idx >= 0 else 0)
        trailing.currentIndexChanged.connect(
            lambda i: self._apply(trailing_period=trailing.itemData(i))
        )
        form.addRow("Trailing period:", trailing)

        context = QCheckBox("Adapt formatting to the target app")
        context.setToolTip(
            "Chat apps (Slack, Discord, WhatsApp…): casual, no stiff trailing period.\n"
            "Email (Outlook, Thunderbird): full sentences and punctuation.\n"
            "Terminals: text left as spoken — no capitalization fixes, no trailing period.\n"
            "AI assistants (Claude, ChatGPT, Perplexity…): wording kept as spoken.\n"
            "Browser tabs count too: Gmail gets email style, WhatsApp Web gets chat style."
        )
        context.setChecked(self.settings.context_formatting)
        context.toggled.connect(lambda v: self._apply(context_formatting=v))
        form.addRow("", context)

        backtrack = QCheckBox(
            'Spoken corrections: "scratch that", "no wait", "מחק את זה"…'
        )
        backtrack.setToolTip(
            "Say \"scratch that\" (or \"no wait\", \"forget that\"…) and the phrase\n"
            "you just said is removed before the text is inserted."
        )
        backtrack.setChecked(self.settings.backtrack_enabled)
        backtrack.toggled.connect(lambda v: self._apply(backtrack_enabled=v))
        form.addRow("", backtrack)

        learn = QCheckBox("Learn from my edits (adds repeated fixes to the dictionary)")
        learn.setToolTip(
            "A few seconds after a dictation is pasted, TalkType re-reads that text\n"
            "box. If you corrected a word, the fix is remembered; a fix seen twice\n"
            "is added to the dictionary automatically. Everything stays on this PC;\n"
            "password fields are never read."
        )
        learn.setChecked(self.settings.auto_learn_words)
        learn.toggled.connect(lambda v: self._apply(auto_learn_words=v))
        form.addRow("", learn)

        levels_group = QGroupBox("Cleanup strength per app type")
        lform = QFormLayout(levels_group)
        lform.addRow(
            QLabel(
                "Full = all rules; Light = tidy punctuation only; Off = raw transcript\n"
                "(dictionary and snippets still apply)."
            )
        )
        from talktype import formatting as _fmt

        style_labels = {
            _fmt.STANDARD: "Everything else",
            _fmt.CHAT: "Chat apps",
            _fmt.EMAIL: "Email",
            _fmt.TERMINAL: "Terminals",
            _fmt.PROMPT: "AI assistants",
        }
        for style in _fmt.STYLES:
            combo = QComboBox()
            combo.addItem("Full cleanup", "full")
            combo.addItem("Light (punctuation only)", "light")
            combo.addItem("Off (raw)", "off")
            idx2 = combo.findData(_fmt.cleanup_level(self.settings, style))
            combo.setCurrentIndex(idx2 if idx2 >= 0 else 0)

            def _level_changed(i, style=style, combo=combo):
                levels = dict(self.settings.style_cleanup_levels)
                levels[style] = combo.itemData(i)
                self._apply(style_cleanup_levels=levels)

            combo.currentIndexChanged.connect(_level_changed)
            lform.addRow(style_labels[style] + ":", combo)
        form.addRow(levels_group)

        group = QGroupBox("AI rewrite (optional, off by default)")
        gform = QFormLayout(group)
        gform.addRow(
            QLabel(
                "Rewrites messy speech with a language model. Rule-based cleanup above\n"
                "stays on either way and needs nothing extra."
            )
        )
        llm_enabled = QCheckBox("Enable AI rewrite")
        llm_enabled.setChecked(self.settings.llm_enabled)
        llm_enabled.toggled.connect(lambda v: self._apply(llm_enabled=v))
        gform.addRow("", llm_enabled)

        provider = QComboBox()
        provider.addItem("Ollama (local — private)", "ollama")
        provider.addItem("ChatGPT plan (sign in — no API key)", "chatgpt")
        provider.addItem("Google Gemini (cloud — free-tier API key)", "gemini")
        for name in ("openai", "anthropic", "groq"):
            provider.addItem(name.capitalize() + " (cloud — your API key)", name)
        idx = provider.findData(self.settings.llm_provider)
        provider.setCurrentIndex(idx if idx >= 0 else 0)
        gform.addRow("Provider:", provider)

        privacy = QLabel()
        privacy.setWordWrap(True)
        gform.addRow("", privacy)

        model = QLineEdit(self.settings.llm_model)
        model.setPlaceholderText("Leave empty for the provider default")
        model.editingFinished.connect(lambda: self._apply(llm_model=model.text().strip()))
        gform.addRow("Model:", model)

        ollama_url = QLineEdit(self.settings.llm_ollama_url)
        ollama_url.editingFinished.connect(
            lambda: self._apply(llm_ollama_url=ollama_url.text().strip() or "http://localhost:11434")
        )
        gform.addRow("Ollama server:", ollama_url)

        key_edit = QLineEdit()
        key_edit.setEchoMode(QLineEdit.Password)
        key_edit.setPlaceholderText("Stored in Windows Credential Manager")
        if cleanup_llm.get_api_key(self.settings.llm_provider):
            key_edit.setPlaceholderText("•••••••• (key saved — type to replace)")
        save_key = QPushButton("Save key")

        def _save_key():
            cleanup_llm.set_api_key(provider.currentData(), key_edit.text().strip())
            key_edit.clear()
            key_edit.setPlaceholderText("•••••••• (key saved — type to replace)")

        save_key.clicked.connect(_save_key)
        row = QHBoxLayout()
        row.addWidget(key_edit)
        row.addWidget(save_key)
        holder = QWidget()
        holder.setLayout(row)
        gform.addRow("API key:", holder)

        # Sign in with ChatGPT (plan usage, no key).
        from talktype import chatgpt_auth

        self._signin_thread: SignInThread | None = None
        chatgpt_status = QLabel()
        chatgpt_status.setOpenExternalLinks(True)
        chatgpt_status.setWordWrap(True)
        signin_btn = QPushButton("Continue with ChatGPT")
        signout_btn = QPushButton("Sign out")
        chatgpt_row = QHBoxLayout()
        chatgpt_row.addWidget(signin_btn)
        chatgpt_row.addWidget(signout_btn)
        chatgpt_row.addStretch()
        chatgpt_holder = QWidget()
        chatgpt_holder.setLayout(chatgpt_row)
        gform.addRow("ChatGPT account:", chatgpt_holder)
        gform.addRow("", chatgpt_status)

        def _chatgpt_refresh_status():
            if chatgpt_auth.signed_in():
                who = chatgpt_auth.account_label()
                chatgpt_status.setText(
                    f"✅ Using your ChatGPT plan as <b>{who}</b> — "
                    "<a href='https://chatgpt.com/settings/usage'>Manage usage</a>"
                )
                signin_btn.setText("Switch account")
                signout_btn.show()
            else:
                chatgpt_status.setText(
                    "Not signed in. Your browser will open; approve TalkType and "
                    "rewrites will use your ChatGPT Plus/Pro plan — no API key."
                )
                signin_btn.setText("Continue with ChatGPT")
                signout_btn.hide()

        def _signin_done(label: str):
            self._signin_thread = None
            signin_btn.setEnabled(True)
            _chatgpt_refresh_status()
            QMessageBox.information(
                self,
                "Connected to ChatGPT",
                f"Signed in as {label}.\n\nAI rewrites will now use your ChatGPT "
                "plan's included usage. You can disconnect TalkType anytime at "
                "chatgpt.com/settings.",
            )

        def _signin_failed(message: str):
            self._signin_thread = None
            signin_btn.setEnabled(True)
            _chatgpt_refresh_status()
            QMessageBox.warning(self, "ChatGPT sign-in failed", message)

        def _start_signin():
            if self._signin_thread is not None:
                return
            signin_btn.setEnabled(False)
            self._signin_thread = SignInThread()
            self._signin_thread.finished_ok.connect(_signin_done)
            self._signin_thread.failed.connect(_signin_failed)
            self._signin_thread.start()

        def _sign_out():
            chatgpt_auth.sign_out()
            _chatgpt_refresh_status()

        signin_btn.clicked.connect(_start_signin)
        signout_btn.clicked.connect(_sign_out)
        _chatgpt_refresh_status()

        def _provider_changed():
            name = provider.currentData()
            local = name in cleanup_llm.LOCAL_PROVIDERS
            is_chatgpt = name == "chatgpt"
            chatgpt_holder.setVisible(is_chatgpt)
            chatgpt_status.setVisible(is_chatgpt)
            if is_chatgpt:
                _chatgpt_refresh_status()
                privacy.setText(
                    "⚠️ <b>Privacy note:</b> your dictated text WILL be sent over the "
                    "internet to OpenAI for rewriting, using your own ChatGPT plan "
                    "(Plus/Pro). No API key is involved and requests are not stored "
                    "by TalkType. Audio itself never leaves this PC."
                )
                privacy.setStyleSheet("color: #b71c1c; font-weight: bold;")
                privacy.setOpenExternalLinks(True)
                ollama_url.setEnabled(False)
                key_edit.setEnabled(False)
                save_key.setEnabled(False)
                return
            if local:
                privacy.setText(
                    "✅ <b>Local:</b> rewriting runs on this PC via Ollama — your text never "
                    "leaves your machine. Requires <a href='https://ollama.com'>Ollama</a> "
                    "to be installed and running."
                )
                privacy.setStyleSheet("color: #2e7d32;")
            elif name == "gemini":
                privacy.setText(
                    "⚠️ <b>Privacy note:</b> your dictated text WILL be sent over the "
                    "internet to Google's servers for rewriting. Get a free key at "
                    "<a href='https://aistudio.google.com/apikey'>aistudio.google.com</a> "
                    "(no credit card). On the <b>free tier Google may use your text to "
                    "improve its products</b>; the paid tier does not. "
                    "Audio itself never leaves this PC."
                )
                privacy.setStyleSheet("color: #b71c1c; font-weight: bold;")
            else:
                privacy.setText(
                    f"⚠️ <b>Privacy note:</b> your dictated text WILL be sent over the "
                    f"internet to {provider.currentText().split(' ')[0]}'s servers for "
                    f"rewriting, using your own API key. Audio itself never leaves this PC."
                )
                privacy.setStyleSheet("color: #b71c1c; font-weight: bold;")
            privacy.setOpenExternalLinks(True)
            ollama_url.setEnabled(local)
            key_edit.setEnabled(not local)
            save_key.setEnabled(not local)

        def _on_provider_index(i):
            self._apply(llm_provider=provider.itemData(i))
            _provider_changed()

        provider.currentIndexChanged.connect(_on_provider_index)
        _provider_changed()

        prompt = QPlainTextEdit(self.settings.llm_prompt)
        prompt.setFixedHeight(70)
        prompt.textChanged.connect(lambda: self._apply(llm_prompt=prompt.toPlainText()))
        gform.addRow("Rewrite prompt:", prompt)

        form.addRow(group)
        return tab

    def _dictionary_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(
            QLabel(
                "Teach TalkType names and jargon. 'Sounds like' lists what the engines\n"
                'mistakenly hear, e.g. phrase "PySide6" sounds like "pie side six".'
            )
        )
        self.dict_table = QTableWidget(0, 3)
        self.dict_table.setHorizontalHeaderLabels(["Phrase", "Sounds like (comma-separated)", "Replace with (optional)"])
        self.dict_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.dict_table)

        buttons = QHBoxLayout()
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(lambda: self.dict_table.insertRow(self.dict_table.rowCount()))
        remove_btn = QPushButton("Remove selected")
        remove_btn.clicked.connect(lambda: self.dict_table.removeRow(self.dict_table.currentRow()))
        save_btn = QPushButton("Save dictionary")
        save_btn.clicked.connect(self._save_dictionary)
        buttons.addWidget(add_btn)
        buttons.addWidget(remove_btn)
        buttons.addStretch()
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

        self._load_dictionary()
        return tab

    def _load_dictionary(self) -> None:
        self.dict_table.setRowCount(0)
        for entry in self.controller.dictionary.entries:
            row = self.dict_table.rowCount()
            self.dict_table.insertRow(row)
            self.dict_table.setItem(row, 0, QTableWidgetItem(entry.phrase))
            self.dict_table.setItem(row, 1, QTableWidgetItem(", ".join(entry.sounds_like)))
            self.dict_table.setItem(row, 2, QTableWidgetItem(entry.replacement))

    def _save_dictionary(self) -> None:
        entries = []
        for row in range(self.dict_table.rowCount()):
            def cell(col, row=row):
                item = self.dict_table.item(row, col)
                return item.text().strip() if item else ""

            phrase = cell(0)
            if not phrase:
                continue
            sounds_like = [s.strip() for s in cell(1).split(",") if s.strip()]
            entries.append(DictEntry(phrase=phrase, sounds_like=sounds_like, replacement=cell(2)))
        self.controller.dictionary.entries = entries
        self.controller.dictionary.save()

    def _snippets_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(
            QLabel(
                'Say the trigger phrase to insert the template. Placeholders: {rest} (words\n'
                'spoken after the trigger), {date}, {time}, {clipboard}.'
            )
        )
        self.snip_table = QTableWidget(0, 2)
        self.snip_table.setHorizontalHeaderLabels(["Trigger phrase", "Template"])
        self.snip_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        layout.addWidget(self.snip_table)

        buttons = QHBoxLayout()
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(lambda: self.snip_table.insertRow(self.snip_table.rowCount()))
        remove_btn = QPushButton("Remove selected")
        remove_btn.clicked.connect(lambda: self.snip_table.removeRow(self.snip_table.currentRow()))
        save_btn = QPushButton("Save snippets")
        save_btn.clicked.connect(self._save_snippets)
        buttons.addWidget(add_btn)
        buttons.addWidget(remove_btn)
        buttons.addStretch()
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

        self._load_snippets()
        return tab

    def _load_snippets(self) -> None:
        self.snip_table.setRowCount(0)
        for snippet in self.controller.snippets.items:
            row = self.snip_table.rowCount()
            self.snip_table.insertRow(row)
            self.snip_table.setItem(row, 0, QTableWidgetItem(snippet.trigger))
            self.snip_table.setItem(row, 1, QTableWidgetItem(snippet.template))

    def _save_snippets(self) -> None:
        items = []
        for row in range(self.snip_table.rowCount()):
            trigger_item = self.snip_table.item(row, 0)
            template_item = self.snip_table.item(row, 1)
            trigger = trigger_item.text().strip() if trigger_item else ""
            template = template_item.text() if template_item else ""
            if trigger and template:
                items.append(Snippet(trigger=trigger, template=template))
        self.controller.snippets.items = items
        self.controller.snippets.save()

    def _stats_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self._stats_label = QLabel()
        self._stats_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._stats_label.setWordWrap(True)
        layout.addWidget(self._stats_label)
        layout.addStretch()
        self._refresh_stats()
        return tab

    def _refresh_stats(self) -> None:
        history = self.controller.history
        if history is None:
            self._stats_label.setText("<p>History is turned off — no stats to show.</p>")
            return
        try:
            s = history.stats()
        except Exception:
            log.exception("Stats failed")
            self._stats_label.setText("<p>Couldn't read the history database.</p>")
            return
        hours, minutes = divmod(int(s["speaking_minutes"]), 60)
        saved_h, saved_m = divmod(int(s["saved_minutes"]), 60)
        apps = "".join(
            f"<tr><td>{app}</td><td align='right'>{words:,}</td></tr>"
            for app, words in s["per_app"][:8]
        )
        langs = ", ".join(f"{lang}: {n}" for lang, n in s["per_language"])
        self._stats_label.setText(
            "<h3>Your dictation stats (all local)</h3>"
            f"<p><b>{s['words']:,}</b> words across <b>{s['dictations']:,}</b> dictations<br>"
            f"Speaking time: <b>{hours}h {minutes}m</b> &nbsp;·&nbsp; "
            f"Average speed: <b>{s['avg_wpm']:.0f} words/min</b><br>"
            f"Estimated time saved vs. typing (40 wpm): <b>{saved_h}h {saved_m}m</b></p>"
            f"<p>Languages — {langs or '—'}</p>"
            "<h4>Top apps (words dictated)</h4>"
            f"<table cellpadding='3'>{apps or '<tr><td>—</td></tr>'}</table>"
        )

    def _about_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        label = QLabel(
            f"<h2>TalkType {__version__}</h2>"
            "<p>Free, open-source voice dictation for Windows.</p>"
            "<p>Transcription runs entirely on this PC. Audio never leaves your machine.<br>"
            "The optional AI rewrite (off by default) is local too when using Ollama;<br>"
            "only the cloud providers (ChatGPT sign-in, or Gemini/OpenAI/Anthropic/Groq keys) send text online.</p>"
            "<p>Engines: NVIDIA Parakeet TDT v3 (English + European), ivrit.ai Whisper (Hebrew),<br>"
            "OpenAI Whisper via faster-whisper (99 languages).</p>"
            "<p>MIT license.</p>"
        )
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(label)
        layout.addStretch()
        return tab

    # ---- entry points from the tray ----

    def showEvent(self, event) -> None:
        # The language can change behind our back (hotkey cycle / tray menu).
        idx = self._lang_combo.findData(self.settings.language_mode)
        if idx >= 0 and idx != self._lang_combo.currentIndex():
            self._lang_combo.blockSignals(True)
            self._lang_combo.setCurrentIndex(idx)
            self._lang_combo.blockSignals(False)
        self._refresh_stats()
        super().showEvent(event)

    def show_and_raise(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def show_history_tab(self) -> None:
        self.tabs.setCurrentWidget(self.history_view)
        self.show_and_raise()
