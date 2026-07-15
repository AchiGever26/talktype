from talktype.history import History


def make_history(tmp_path):
    return History(path=tmp_path / "history.db")


def test_add_and_recent(tmp_path):
    h = make_history(tmp_path)
    h.add("notepad.exe", "en", 1200, "raw hello", "Hello.")
    entries = h.recent()
    assert len(entries) == 1
    assert entries[0].final_text == "Hello."
    assert entries[0].app_name == "notepad.exe"


def test_search_fts(tmp_path):
    h = make_history(tmp_path)
    h.add("a.exe", "en", 1, "", "the quick brown fox")
    h.add("b.exe", "en", 1, "", "hello world")
    results = h.search("quick")
    assert len(results) == 1
    assert "fox" in results[0].final_text


def test_search_hebrew(tmp_path):
    h = make_history(tmp_path)
    h.add("a.exe", "he", 1, "", "שלום עולם")
    assert len(h.search("שלום")) == 1


def test_search_odd_syntax_falls_back(tmp_path):
    h = make_history(tmp_path)
    h.add("a.exe", "en", 1, "", 'text with "quotes" inside')
    assert len(h.search('"quotes"')) == 1


def test_delete_and_clear(tmp_path):
    h = make_history(tmp_path)
    h.add("a.exe", "en", 1, "", "one")
    h.add("a.exe", "en", 1, "", "two")
    entries = h.recent()
    h.delete(entries[0].id)
    assert len(h.recent()) == 1
    h.clear()
    assert h.recent() == []


def test_prune_keeps_recent(tmp_path):
    h = make_history(tmp_path)
    h.add("a.exe", "en", 1, "", "fresh")
    h.conn.execute("UPDATE dictations SET ts = ts - 100*86400")
    h.conn.commit()
    h.add("a.exe", "en", 1, "", "new")
    h.prune(30)
    entries = h.recent()
    assert len(entries) == 1
    assert entries[0].final_text == "new"
