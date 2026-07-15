import json

from talktype import config


def test_defaults_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(config.paths, "settings_file", lambda: tmp_path / "settings.json")
    settings = config.load()
    assert settings.hotkey == "ctrl+cmd"
    assert settings.language_mode == "auto"


def test_save_and_load_roundtrip(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(config.paths, "settings_file", lambda: path)
    settings = config.Settings(hotkey="f9", language_mode="he")
    config.save(settings)
    loaded = config.load()
    assert loaded.hotkey == "f9"
    assert loaded.language_mode == "he"


def test_unknown_keys_ignored(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(config.paths, "settings_file", lambda: path)
    path.write_text(json.dumps({"hotkey": "f8", "future_option": True}), encoding="utf-8")
    loaded = config.load()
    assert loaded.hotkey == "f8"


def test_corrupt_file_returns_defaults(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(config.paths, "settings_file", lambda: path)
    path.write_text("{not json", encoding="utf-8")
    assert config.load().hotkey == "ctrl+cmd"
