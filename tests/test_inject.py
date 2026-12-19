"""Tests for text-injection dispatch and the UIA splice helper."""

from talktype import inject, uia

# --- splice: the pure text math behind direct insertion ---


def test_splice_at_caret_middle():
    assert uia.splice("hello world", 5, 5, ",") == ("hello, world", 6)


def test_splice_replaces_selection():
    assert uia.splice("hello world", 6, 11, "there") == ("hello there", 11)


def test_splice_empty_field():
    assert uia.splice("", 0, 0, "hi") == ("hi", 2)


def test_splice_clamps_out_of_range_offsets():
    assert uia.splice("abc", 10, 20, "X") == ("abcX", 4)
    assert uia.splice("abc", -5, 1, "X") == ("Xbc", 1)


def test_splice_hebrew():
    value, caret = uia.splice("שלום עולם", 4, 4, " רב")
    assert value == "שלום רב עולם"
    assert caret == 7


# --- inject() dispatch for the "uia" method ---


def test_uia_method_skips_clipboard_on_success(monkeypatch):
    calls = []
    monkeypatch.setattr(inject, "inject_via_uia", lambda t: calls.append(("uia", t)) or True)
    monkeypatch.setattr(
        inject, "inject_via_clipboard", lambda t, d: calls.append(("clip", t)) or True
    )
    assert inject.inject("hi", method="uia") is True
    assert calls == [("uia", "hi")]


def test_uia_method_falls_back_to_clipboard(monkeypatch):
    calls = []
    monkeypatch.setattr(inject, "inject_via_uia", lambda t: False)
    monkeypatch.setattr(
        inject, "inject_via_clipboard", lambda t, d: calls.append(("clip", t)) or True
    )
    assert inject.inject("hi", method="uia") is True
    assert calls == [("clip", "hi")]


def test_uia_method_falls_back_on_exception(monkeypatch):
    def boom(_):
        raise RuntimeError("COM exploded")

    calls = []
    monkeypatch.setattr(inject, "inject_via_uia", boom)
    monkeypatch.setattr(
        inject, "inject_via_clipboard", lambda t, d: calls.append(("clip", t)) or True
    )
    assert inject.inject("hi", method="uia") is True
    assert calls == [("clip", "hi")]


def test_empty_text_is_a_noop(monkeypatch):
    monkeypatch.setattr(
        inject, "inject_via_uia", lambda t: (_ for _ in ()).throw(AssertionError)
    )
    assert inject.inject("", method="uia") is True
