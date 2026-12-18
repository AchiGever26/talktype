from talktype import backtrack


def test_no_trigger_untouched():
    assert backtrack.apply("Send it Monday.", "en") == "Send it Monday."


def test_scratch_that_deletes_previous_clause():
    out = backtrack.apply("Hi Dana. Send it Monday, scratch that, Tuesday.", "en")
    assert out == "Hi Dana. Tuesday."


def test_trigger_without_punctuation():
    out = backtrack.apply("send it monday scratch that tuesday", "en")
    assert out == "tuesday"


def test_trigger_at_start_only_removes_phrase():
    assert backtrack.apply("scratch that hello world", "en") == "hello world"


def test_trigger_at_end_removes_last_clause():
    out = backtrack.apply("Meet at five. Actually no.", "en")
    assert out == "Meet at five."


def test_no_wait_variant():
    out = backtrack.apply("Call him tomorrow no wait on Friday", "en")
    assert out == "on Friday"


def test_multiple_triggers():
    out = backtrack.apply(
        "Buy milk, scratch that, buy bread, no wait, buy eggs.", "en"
    )
    assert out == "buy eggs."


def test_hebrew_trigger():
    out = backtrack.apply("תשלח את זה ביום שני, מחק את זה, ביום שלישי.", "he")
    assert out == "ביום שלישי."


def test_unknown_language_passthrough():
    text = "bonjour scratch that monde"
    assert backtrack.apply(text, "fr") == text


def test_scratch_inside_word_not_matched():
    text = "the scratchpad is useful"
    assert backtrack.apply(text, "en") == text


def test_trigger_with_internal_comma_en():
    # ASR often writes "No, wait" - the comma must not break the trigger.
    assert backtrack.apply("meet on Monday, no, wait, Tuesday", "en") == "Tuesday"


def test_trigger_with_internal_comma_he():
    assert backtrack.apply("\u05d1\u05d9\u05d5\u05dd \u05e8\u05d1\u05d9\u05e2\u05d9, \u05e8\u05d2\u05e2, \u05dc\u05d0, \u05d1\u05d9\u05d5\u05dd \u05d7\u05de\u05d9\u05e9\u05d9", "he") == "\u05d1\u05d9\u05d5\u05dd \u05d7\u05de\u05d9\u05e9\u05d9"
