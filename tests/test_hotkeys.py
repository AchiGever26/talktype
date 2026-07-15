from pynput import keyboard

from talktype.hotkeys import parse_combo


def test_parse_ctrl_win():
    combo = parse_combo("ctrl+cmd")
    assert keyboard.Key.ctrl_l in combo
    assert keyboard.Key.cmd in combo


def test_parse_win_alias():
    assert parse_combo("win") == parse_combo("cmd")


def test_parse_function_key():
    assert parse_combo("f9") == {keyboard.Key.f9}


def test_parse_char_key():
    combo = parse_combo("ctrl+d")
    assert keyboard.KeyCode.from_char("d") in combo


def test_parse_unknown_ignored():
    assert parse_combo("notakey") == set()
