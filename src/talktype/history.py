"""Local dictation history: SQLite with FTS5 full-text search."""

import logging
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from talktype import paths

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS dictations(
    id INTEGER PRIMARY KEY,
    ts INTEGER NOT NULL,
    app_name TEXT,
    language TEXT,
    duration_ms INTEGER,
    raw_text TEXT,
    final_text TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS dictations_fts USING fts5(
    raw_text, final_text, content=dictations, content_rowid=id
);
CREATE TRIGGER IF NOT EXISTS dictations_ai AFTER INSERT ON dictations BEGIN
    INSERT INTO dictations_fts(rowid, raw_text, final_text)
    VALUES (new.id, new.raw_text, new.final_text);
END;
CREATE TRIGGER IF NOT EXISTS dictations_ad AFTER DELETE ON dictations BEGIN
    INSERT INTO dictations_fts(dictations_fts, rowid, raw_text, final_text)
    VALUES ('delete', old.id, old.raw_text, old.final_text);
END;
"""


@dataclass
class HistoryEntry:
    id: int
    ts: int
    app_name: str
    language: str
    duration_ms: int
    raw_text: str
    final_text: str


class History:
    """One instance per thread (sqlite connections are not shared across threads)."""

    def __init__(self, path: Path | None = None):
        self.path = path or paths.history_db_file()
        self.conn = sqlite3.connect(str(self.path))
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def add(
        self, app_name: str, language: str, duration_ms: int, raw_text: str, final_text: str
    ) -> None:
        self.conn.execute(
            "INSERT INTO dictations(ts, app_name, language, duration_ms, raw_text, final_text)"
            " VALUES (?,?,?,?,?,?)",
            (int(time.time()), app_name, language, duration_ms, raw_text, final_text),
        )
        self.conn.commit()

    def _rows(self, cursor) -> list[HistoryEntry]:
        return [HistoryEntry(*row) for row in cursor.fetchall()]

    def recent(self, limit: int = 200) -> list[HistoryEntry]:
        cur = self.conn.execute(
            "SELECT id, ts, app_name, language, duration_ms, raw_text, final_text"
            " FROM dictations ORDER BY ts DESC LIMIT ?",
            (limit,),
        )
        return self._rows(cur)

    def search(self, query: str, limit: int = 200) -> list[HistoryEntry]:
        query = query.strip()
        if not query:
            return self.recent(limit)
        try:
            cur = self.conn.execute(
                "SELECT d.id, d.ts, d.app_name, d.language, d.duration_ms, d.raw_text, d.final_text"
                " FROM dictations_fts f JOIN dictations d ON d.id = f.rowid"
                " WHERE dictations_fts MATCH ? ORDER BY d.ts DESC LIMIT ?",
                (f'"{query}"*', limit),
            )
            return self._rows(cur)
        except sqlite3.OperationalError:
            # FTS query syntax edge cases -> plain substring search.
            like = f"%{query}%"
            cur = self.conn.execute(
                "SELECT id, ts, app_name, language, duration_ms, raw_text, final_text"
                " FROM dictations WHERE final_text LIKE ? OR raw_text LIKE ?"
                " ORDER BY ts DESC LIMIT ?",
                (like, like, limit),
            )
            return self._rows(cur)

    def stats(self, typing_wpm: int = 40) -> dict:
        """Lifetime numbers for the Stats tab. All computed locally.

        Time saved = how long the words would take to type at `typing_wpm`
        minus the time actually spent speaking (never negative).
        """
        cur = self.conn.execute(
            "SELECT app_name, language, duration_ms, final_text FROM dictations"
        )
        total_words = 0
        total_ms = 0
        count = 0
        per_app: dict[str, int] = {}
        per_language: dict[str, int] = {}
        for app_name, language, duration_ms, final_text in cur.fetchall():
            words = len((final_text or "").split())
            total_words += words
            total_ms += duration_ms or 0
            count += 1
            app = (app_name or "unknown").lower()
            per_app[app] = per_app.get(app, 0) + words
            lang = language or "?"
            per_language[lang] = per_language.get(lang, 0) + 1
        speaking_minutes = total_ms / 60000
        avg_wpm = (total_words / speaking_minutes) if speaking_minutes > 0.05 else 0.0
        typing_minutes = total_words / typing_wpm if typing_wpm else 0.0
        return {
            "dictations": count,
            "words": total_words,
            "speaking_minutes": speaking_minutes,
            "avg_wpm": avg_wpm,
            "saved_minutes": max(0.0, typing_minutes - speaking_minutes),
            "per_app": sorted(per_app.items(), key=lambda kv: kv[1], reverse=True),
            "per_language": sorted(
                per_language.items(), key=lambda kv: kv[1], reverse=True
            ),
        }

    def delete(self, entry_id: int) -> None:
        self.conn.execute("DELETE FROM dictations WHERE id = ?", (entry_id,))
        self.conn.commit()

    def clear(self) -> None:
        self.conn.execute("DELETE FROM dictations")
        self.conn.commit()

    def prune(self, retention_days: int) -> None:
        if retention_days <= 0:
            return
        cutoff = int(time.time()) - retention_days * 86400
        self.conn.execute("DELETE FROM dictations WHERE ts < ?", (cutoff,))
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()
