"""Filesystem locations for settings, models, history, and logs."""

import os
import sys
from pathlib import Path

APP_NAME = "TalkType"


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def app_data_dir() -> Path:
    """Roaming user data: settings, dictionary, snippets, history."""
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def local_data_dir() -> Path:
    """Machine-local data: models, logs."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    path = Path(base) / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def models_dir() -> Path:
    path = local_data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = local_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_file() -> Path:
    return app_data_dir() / "settings.json"


def dictionary_file() -> Path:
    return app_data_dir() / "dictionary.json"


def snippets_file() -> Path:
    return app_data_dir() / "snippets.json"


def learned_file() -> Path:
    """Correction candidates observed by auto-learn (counts, not yet promoted)."""
    return app_data_dir() / "learned.json"


def history_db_file() -> Path:
    return app_data_dir() / "history.db"


def resources_dir() -> Path:
    """Bundled read-only resources (filler lists, etc.)."""
    if is_frozen():
        return Path(sys._MEIPASS) / "talktype" / "resources"  # type: ignore[attr-defined]
    return Path(__file__).parent / "resources"


def assets_dir() -> Path:
    """Icons and sounds shipped next to the package."""
    if is_frozen():
        return Path(sys._MEIPASS) / "assets"  # type: ignore[attr-defined]
    return Path(__file__).parent.parent.parent / "assets"
