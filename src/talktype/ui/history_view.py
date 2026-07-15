"""Searchable dictation history tab."""

from datetime import datetime

from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)


class HistoryView(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search dictations…")
        self.search.textChanged.connect(self.refresh)
        top.addWidget(self.search)
        clear_btn = QPushButton("Clear all")
        clear_btn.clicked.connect(self._clear_all)
        top.addWidget(clear_btn)
        layout.addLayout(top)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["When", "App", "Language", "Text"])
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)

        buttons = QHBoxLayout()
        copy_btn = QPushButton("Copy")
        copy_btn.clicked.connect(self._copy_selected)
        delete_btn = QPushButton("Delete")
        delete_btn.clicked.connect(self._delete_selected)
        buttons.addWidget(copy_btn)
        buttons.addWidget(delete_btn)
        buttons.addStretch()
        self.status = QLabel("")
        buttons.addWidget(self.status)
        layout.addLayout(buttons)

        self._ids: list[int] = []

    def refresh(self) -> None:
        history = self.controller.history
        self.table.setRowCount(0)
        self._ids = []
        if history is None:
            self.status.setText("History is disabled in Settings.")
            return
        entries = history.search(self.search.text())
        self.status.setText(f"{len(entries)} entries")
        for entry in entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            when = datetime.fromtimestamp(entry.ts).strftime("%Y-%m-%d %H:%M")
            self.table.setItem(row, 0, QTableWidgetItem(when))
            self.table.setItem(row, 1, QTableWidgetItem(entry.app_name or ""))
            self.table.setItem(row, 2, QTableWidgetItem(entry.language or ""))
            text_item = QTableWidgetItem(entry.final_text.replace("\n", " ")[:200])
            text_item.setToolTip(entry.final_text)
            self.table.setItem(row, 3, text_item)
            self._ids.append(entry.id)

    def _selected_id(self) -> int | None:
        row = self.table.currentRow()
        return self._ids[row] if 0 <= row < len(self._ids) else None

    def _copy_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._ids):
            item = self.table.item(row, 3)
            QApplication.clipboard().setText(item.toolTip() or item.text())

    def _delete_selected(self) -> None:
        entry_id = self._selected_id()
        if entry_id is not None and self.controller.history:
            self.controller.history.delete(entry_id)
            self.refresh()

    def _clear_all(self) -> None:
        if self.controller.history is None:
            return
        answer = QMessageBox.question(
            self, "Clear history", "Delete all dictation history? This cannot be undone."
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.controller.history.clear()
            self.refresh()

    def showEvent(self, event) -> None:
        self.refresh()
        super().showEvent(event)
