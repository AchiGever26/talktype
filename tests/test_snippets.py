from talktype.snippets import Snippet, Snippets


def make_snippets(tmp_path, items):
    s = Snippets(path=tmp_path / "snips.json")
    s.items = items
    return s


def test_exact_match(tmp_path):
    s = make_snippets(tmp_path, [Snippet("my sign off", "Best regards,\nAbe")])
    assert s.apply("My sign off.") == "Best regards,\nAbe"


def test_prefix_match_with_rest(tmp_path):
    s = make_snippets(tmp_path, [Snippet("answer with", "The answer is: {rest}")])
    assert s.apply("Answer with forty two") == "The answer is: forty two"


def test_no_match_passthrough(tmp_path):
    s = make_snippets(tmp_path, [Snippet("my sign off", "x")])
    assert s.apply("hello world") == "hello world"


def test_longest_trigger_wins(tmp_path):
    s = make_snippets(
        tmp_path,
        [Snippet("email", "SHORT"), Snippet("email work", "WORK")],
    )
    assert s.apply("email work") == "WORK"


def test_date_placeholder(tmp_path):
    s = make_snippets(tmp_path, [Snippet("today", "Date: {date}")])
    result = s.apply("today")
    assert result.startswith("Date: 2")
    assert len(result) == len("Date: YYYY-MM-DD")


def test_save_load_roundtrip(tmp_path):
    s = make_snippets(tmp_path, [Snippet("a", "b")])
    s.save()
    s2 = Snippets(path=tmp_path / "snips.json")
    assert s2.items == [Snippet("a", "b")]
