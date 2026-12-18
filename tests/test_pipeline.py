"""Pipeline behavior around spoken corrections and the LLM rewrite."""

import pytest

from talktype import cleanup_llm, config
from talktype.config import Settings
from talktype.dictionary import Dictionary
from talktype.pipeline import Pipeline
from talktype.snippets import Snippets


@pytest.fixture
def make_pipeline(tmp_path):
    def _make(settings):
        return Pipeline(
            settings,
            Dictionary(path=tmp_path / "d.json"),
            Snippets(path=tmp_path / "s.json"),
        )

    return _make


def test_llm_off_backtrack_applies(make_pipeline):
    p = make_pipeline(Settings(llm_enabled=False))
    out = p.process("send it monday, scratch that, tuesday", "en")
    assert out.lower().startswith("tuesday")
    assert "monday" not in out.lower()


def test_llm_on_gets_uncorrected_text_and_rule_fallback(monkeypatch, make_pipeline):
    seen = {}

    def fake_rewrite(text, settings, hint="", fallback=None):
        seen["text"] = text
        seen["fallback"] = fallback
        return "LLM OUT"

    monkeypatch.setattr(cleanup_llm, "rewrite", fake_rewrite)
    p = make_pipeline(Settings(llm_enabled=True, llm_provider="chatgpt"))
    out = p.process("tell him I arrive monday, scratch that, tuesday", "en")
    assert out == "LLM OUT"
    # The LLM sees the correction phrase itself, with the words before it kept.
    assert "scratch that" in seen["text"].lower()
    assert "tell him i arrive" in seen["text"].lower()
    # The fallback is the rule-backtracked version.
    assert "scratch that" not in seen["fallback"].lower()
    assert "monday" not in seen["fallback"].lower()


def test_llm_failure_falls_back_to_backtracked(monkeypatch, make_pipeline):
    from talktype import chatgpt_auth

    monkeypatch.setattr(chatgpt_auth, "get_access_token", lambda: "")  # not signed in
    p = make_pipeline(Settings(llm_enabled=True, llm_provider="chatgpt"))
    out = p.process("send it monday, scratch that, tuesday", "en")
    assert "monday" not in out.lower()
    assert out.lower().startswith("tuesday")


def test_old_default_prompt_migrates(tmp_path, monkeypatch):
    from talktype import paths

    old = (
        "Rewrite this dictated text: fix grammar and punctuation, remove filler "
        "words and false starts, preserve the meaning and the language. Output "
        "only the rewritten text."
    )
    f = tmp_path / "settings.json"
    import json

    f.write_text(json.dumps({"llm_prompt": old}), encoding="utf-8")
    monkeypatch.setattr(paths, "settings_file", lambda: f)
    s = config.load()
    assert "self-corrections" in s.llm_prompt


def test_custom_prompt_not_migrated(tmp_path, monkeypatch):
    from talktype import paths

    f = tmp_path / "settings.json"
    f.write_text('{"llm_prompt": "my own prompt"}', encoding="utf-8")
    monkeypatch.setattr(paths, "settings_file", lambda: f)
    assert config.load().llm_prompt == "my own prompt"
