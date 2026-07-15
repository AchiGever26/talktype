from talktype.dictionary import DictEntry, Dictionary


def make_dict(tmp_path, entries):
    d = Dictionary(path=tmp_path / "dict.json")
    d.entries = entries
    return d


def test_sounds_like_replacement(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="PySide6", sounds_like=["pie side six"])])
    assert d.apply("I used pie side six today") == "I used PySide6 today"


def test_case_correction_of_phrase(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="kubectl")])
    assert d.apply("run KubeCtl get pods") == "run kubectl get pods"


def test_replacement_override(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="my email", replacement="abe@example.com")])
    assert d.apply("send it to my email please") == "send it to abe@example.com please"


def test_no_partial_word_match(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="cat")])
    assert d.apply("the catalog is big") == "the catalog is big"


def test_hotwords_and_prompt(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="TalkType"), DictEntry(phrase="Parakeet")])
    assert d.hotwords() == "TalkType Parakeet"
    assert d.initial_prompt() == "Glossary: TalkType, Parakeet."


def test_save_load_roundtrip(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="PySide6", sounds_like=["pie side six"])])
    d.save()
    d2 = Dictionary(path=tmp_path / "dict.json")
    assert len(d2.entries) == 1
    assert d2.entries[0].phrase == "PySide6"
    assert d2.entries[0].sounds_like == ["pie side six"]


def test_hebrew_entry(tmp_path):
    d = make_dict(tmp_path, [DictEntry(phrase="תל אביב", sounds_like=["תל אבים"])])
    assert d.apply("נסעתי לתל אבים אתמול") == "נסעתי לתל אביב אתמול"
