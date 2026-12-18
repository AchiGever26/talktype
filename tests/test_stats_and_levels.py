from talktype import formatting
from talktype.cleanup_rules import remove_fillers
from talktype.config import Settings
from talktype.history import History


def test_cleanup_level_default_full():
    s = Settings()
    assert formatting.cleanup_level(s, formatting.CHAT) == "full"


def test_cleanup_level_light_disables_rules():
    s = Settings(style_cleanup_levels={"terminal": "light"})
    eff = formatting.apply_cleanup_level(s, formatting.cleanup_level(s, "terminal"))
    assert eff.remove_fillers is False
    assert eff.fix_casing is False
    assert eff.cleanup_enabled is True  # punctuation normalization still runs


def test_cleanup_level_off_disables_cleanup_and_llm():
    s = Settings(style_cleanup_levels={"prompt": "off"}, llm_enabled=True)
    eff = formatting.apply_cleanup_level(s, formatting.cleanup_level(s, "prompt"))
    assert eff.cleanup_enabled is False
    assert eff.llm_enabled is False


def test_cleanup_level_bad_value_falls_back_to_full():
    s = Settings(style_cleanup_levels={"chat": "banana"})
    assert formatting.cleanup_level(s, "chat") == "full"


def test_history_stats(tmp_path):
    h = History(path=tmp_path / "h.db")
    h.add("word.exe", "en", 60_000, "raw one", "one two three four")  # 4 words / 1 min
    h.add("slack.exe", "he", 30_000, "raw two", "שלום לכולם")  # 2 words / 0.5 min
    s = h.stats(typing_wpm=40)
    assert s["dictations"] == 2
    assert s["words"] == 6
    assert abs(s["speaking_minutes"] - 1.5) < 0.01
    assert s["per_app"][0] == ("word.exe", 4)
    assert ("en", 1) in s["per_language"] and ("he", 1) in s["per_language"]
    h.close()


def test_history_stats_empty(tmp_path):
    h = History(path=tmp_path / "h.db")
    s = h.stats()
    assert s["dictations"] == 0 and s["words"] == 0 and s["avg_wpm"] == 0
    h.close()


def test_you_know_kept_in_real_grammar():
    out = remove_fillers("I wanted to let you know that the meeting moved", "en")
    assert "let you know that" in out


def test_you_know_removed_when_set_off():
    assert remove_fillers("it was, you know, fine", "en") == "it was, fine"


def test_stutter_collapsed_en():
    out = remove_fillers("I think we uh we need it before um before the call", "en")
    assert out == "I think we need it before the call"


def test_hebrew_doubling_preserved():
    assert "\u05d9\u05d5\u05dd \u05d9\u05d5\u05dd" in remove_fillers("\u05d0\u05e0\u05d9 \u05e8\u05e5 \u05d9\u05d5\u05dd \u05d9\u05d5\u05dd", "he")
