"""Local demo inbox. Store only incident IDs, room numbers, outcomes and timestamps."""
import sqlite3
import threading
import time


class Inbox:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.unavailable=False
        self.last=[]
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=0.5)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS handoffs (
            id TEXT PRIMARY KEY, room INTEGER, reason TEXT, created REAL,
            acknowledged REAL, simulated_call REAL, closed REAL)""")

        self.db.execute("""CREATE TABLE IF NOT EXISTS voice_checks (
            id TEXT PRIMARY KEY, room INTEGER, created REAL)""")

    def begin_check(self, event):
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO voice_checks VALUES(?,?,?)",
                            (event["id"],event["room"],time.time()))

    def finish_check(self, key):
        with self.lock, self.db:
            self.db.execute("DELETE FROM voice_checks WHERE id=?",(key,))

    def recover(self):
        # Run only when the singleton gateway starts. No audio or transcripts on disk.
        with self.lock, self.db:
            self.db.execute("""INSERT OR IGNORE INTO handoffs(id,room,reason,created)
                SELECT id,room,'Voice check interrupted',created FROM voice_checks""")
            self.db.execute("DELETE FROM voice_checks")

    def post(self, event):
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO handoffs(id,room,reason,created) VALUES (?,?,?,?)",
                            (event["id"], event["room"], event["voice"], time.time()))

            self.db.execute("DELETE FROM voice_checks WHERE id=?",(event["id"],))

    def action(self, key, op):
        # Acknowledgement is a separate action from the simulated call.
        sql = {
            "ack": "UPDATE handoffs SET acknowledged=? WHERE id=? AND acknowledged IS NULL AND closed IS NULL",
            "drill": """UPDATE handoffs SET simulated_call=? WHERE id=? AND acknowledged IS NOT NULL
                        AND simulated_call IS NULL AND closed IS NULL AND reason IN ('Help requested','No response')""",
            "resolve": "UPDATE handoffs SET closed=? WHERE id=? AND closed IS NULL AND acknowledged IS NOT NULL",
        }
        with self.lock, self.db:
            return self.db.execute(sql[op], (time.time(),key)).rowcount > 0

    def pending(self):
        with self.lock:
            try:
                self.last = [dict(r) for r in self.db.execute("""SELECT * FROM handoffs WHERE closed IS NULL
                ORDER BY acknowledged IS NULL DESC, reason IN ('Help requested','No response') DESC, created DESC""")]
                self.unavailable=False
            except sqlite3.Error:
                self.unavailable=True
            return self.last

inbox = Inbox("state/handoffs.sqlite")
