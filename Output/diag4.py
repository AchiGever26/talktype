import os
import sqlite3

db = os.path.expandvars(r"%APPDATA%\TalkType\history.db")
conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
for ts, app, lang, raw, final in conn.execute(
    "SELECT ts, app_name, language, raw_text, final_text FROM dictations"
    " ORDER BY ts DESC LIMIT 4"
):
    print(f"--- ts={ts} app={app} lang={lang}")
    print("RAW  :", raw)
    print("FINAL:", final)
