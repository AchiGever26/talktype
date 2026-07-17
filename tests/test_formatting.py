from talktype import formatting
from talktype.config import Settings
from talktype.dictionary import Dictionary
from talktype.pipeline import Pipeline
from talktype.snippets import Snippets


def make_pipeline(tmp_path, **overrides):
    settings = Settings(**overrides)
    return Pipeline(
        settings,
        Dictionary(path=tmp_path / "d.json"),
        Snippets(path=tmp_path / "s.json"),
    )


def test_style_mapping():
    assert formatting.style_for_app("Slack.exe") == formatting.CHAT
    assert formatting.style_for_app("OUTLOOK.EXE") == formatting.EMAIL
    assert formatting.style_for_app("WindowsTerminal.exe") == formatting.TERMINAL
    assert formatting.style_for_app("notepad.exe") == formatting.STANDARD
    assert formatting.style_for_app("") == formatting.STANDARD


def test_user_override_wins():
    assert (
        formatting.style_for_app("notepad.exe", {"notepad.exe": "chat"}) == formatting.CHAT
    )


def test_chat_strips_trailing_period_on_short_message(tmp_path):
    pipe = make_pipeline(tmp_path)
    assert pipe.process("sounds good to me.", "en", "slack.exe") == "Sounds good to me"


def test_email_keeps_trailing_period(tmp_path):
    pipe = make_pipeline(tmp_path)
    assert pipe.process("sounds good to me.", "en", "outlook.exe") == "Sounds good to me."


def test_terminal_preserves_casing_and_strips_period(tmp_path):
    pipe = make_pipeline(tmp_path)
    result = pipe.process("git status.", "en", "WindowsTerminal.exe")
    assert result == "git status"


def test_disabled_context_formatting_uses_standard(tmp_path):
    pipe = make_pipeline(tmp_path, context_formatting=False)
    assert pipe.process("git status.", "en", "WindowsTerminal.exe") == "Git status."


def test_llm_hints_exist_per_style():
    assert "chat" in formatting.llm_hint(formatting.CHAT)
    assert "email" in formatting.llm_hint(formatting.EMAIL)
    assert "terminal" in formatting.llm_hint(formatting.TERMINAL)
    assert formatting.llm_hint(formatting.STANDARD) == ""
