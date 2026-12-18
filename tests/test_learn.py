from talktype.dictionary import Dictionary
from talktype.learn import Learner, extract_corrections


def test_untouched_text_no_corrections():
    assert extract_corrections("hello world", "hello world") == []


def test_untouched_inside_larger_field():
    assert extract_corrections("hello world", "Dear team, hello world, thanks") == []


def test_single_word_correction():
    out = extract_corrections(
        "meet avram at noon tomorrow", "meet Avraham at noon tomorrow"
    )
    assert ("avram", "Avraham") in out


def test_vanished_paste_learns_nothing():
    assert extract_corrections("meet avram at noon", "completely different text") == []


def test_long_replacements_ignored():
    pasted = "a b c d e f g h"
    observed = "one two three four five six seven eight"
    assert extract_corrections(pasted, observed) == []


def test_learner_promotes_after_two_sightings(tmp_path):
    d = Dictionary(path=tmp_path / "dict.json")
    learner = Learner(d, path=tmp_path / "learned.json")
    pasted = "ask pie side six about it today"
    observed = "ask PySide6 about it today"
    assert learner.observe(pasted, observed) == []  # first sighting: candidate only
    promoted = learner.observe(pasted, observed)  # second sighting: promoted
    assert ("pie side six", "PySide6") in promoted
    assert any(e.phrase == "PySide6" for e in d.entries)
    # Third sighting: already in the dictionary, nothing new.
    assert learner.observe(pasted, observed) == []


def test_learner_persists_candidates(tmp_path):
    d = Dictionary(path=tmp_path / "dict.json")
    path = tmp_path / "learned.json"
    pasted, observed = "email tamar about it", "email Tamir about it"
    Learner(d, path=path).observe(pasted, observed)
    promoted = Learner(d, path=path).observe(pasted, observed)  # fresh instance
    assert ("tamar", "Tamir") in promoted
