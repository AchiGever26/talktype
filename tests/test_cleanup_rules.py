from talktype import cleanup_rules
from talktype.config import Settings


def clean(text, language="en", **overrides):
    settings = Settings(**overrides)
    return cleanup_rules.clean(text, language, settings)


def test_removes_fillers_and_normalizes():
    assert clean("um so basically this is uh a test") == "So this is a test"


def test_messy_sentence():
    result = clean("uh, I think, um, we should, you know, ship it.")
    assert result == "I think, we should, ship it."


def test_filler_inside_word_survives():
    # "um" inside "umbrella", "uh" inside... word-boundary check
    assert clean("the umbrella is here") == "The umbrella is here"


def test_i_capitalization():
    assert clean("i think i can") == "I think I can"


def test_sentence_casing():
    assert clean("hello there. how are you? fine.") == "Hello there. How are you? Fine."


def test_hebrew_skips_casing_and_removes_hebrew_fillers():
    result = clean("אה אני חושב כאילו שזה עובד", language="he")
    assert result == "אני חושב שזה עובד"


def test_punctuation_spacing():
    assert clean("hello ,world .next") == "Hello, world. Next"


def test_trailing_period_strip():
    assert clean("send the file.", trailing_period="strip") == "Send the file"


def test_trailing_period_smart_keeps_long_text():
    text = "this is a much longer sentence that easily exceeds the smart threshold for stripping."
    assert clean(text, trailing_period="smart").endswith(".")


def test_spoken_punctuation():
    result = clean("hello new line how are you question mark", spoken_punctuation=True)
    assert result == "Hello\nHow are you?"


def test_cleanup_disabled_passthrough():
    assert clean("um hello ", cleanup_enabled=False) == "um hello"


def test_custom_fillers():
    assert clean("well anyway hello", custom_fillers=["well anyway"]) == "Hello"
