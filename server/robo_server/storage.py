"""Perzistentné údaje: profil dieťaťa (FR-07) a anonymizovaný log tém (FR-08).

Použité je SQLite zo štandardnej knižnice – pre prototyp s jednotkami zariadení
stačí. Návrh v DP spomína relačnú databázu; prechod na PostgreSQL by znamenal
iba výmenu tejto triedy.

Log tém obsahuje iba **kategóriu** otázky a čas, nikdy text otázky ani odpovede
(GDPR čl. 5 ods. 1 písm. c – minimalizácia údajov).
"""

from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import asdict, dataclass

TOPICS = (
    "príroda a zvieratá",
    "vesmír a veda",
    "technika",
    "rozprávky a hry",
    "jazyk a učenie",
    "pocity a vzťahy",
    "telo a zdravie",
    "citlivá téma",
    "iné",
)


@dataclass
class ChildProfile:
    device_id: str
    name: str = ""
    age: int = 6
    interests: str = ""
    updated_at: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


class Storage:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            import os

            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS child_profile (
                    device_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    age INTEGER NOT NULL DEFAULT 6,
                    interests TEXT NOT NULL DEFAULT '',
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS topic_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    ts REAL NOT NULL,
                    topic TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS topic_log_dev ON topic_log(device_id, ts);
                """
            )

    # --- profil ---
    def get_profile(self, device_id: str) -> ChildProfile | None:
        with self._lock:
            row = self._db.execute(
                "SELECT device_id, name, age, interests, updated_at FROM child_profile WHERE device_id=?",
                (device_id,),
            ).fetchone()
        return ChildProfile(*row) if row else None

    def upsert_profile(self, p: ChildProfile) -> ChildProfile:
        p.updated_at = time.time()
        with self._lock, self._db:
            self._db.execute(
                """INSERT INTO child_profile(device_id, name, age, interests, updated_at)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(device_id) DO UPDATE SET name=excluded.name, age=excluded.age,
                   interests=excluded.interests, updated_at=excluded.updated_at""",
                (p.device_id, p.name, p.age, p.interests, p.updated_at),
            )
        return p

    # --- log tém ---
    def log_topic(self, device_id: str, topic: str, ts: float | None = None) -> None:
        if topic not in TOPICS:
            topic = "iné"
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO topic_log(device_id, ts, topic) VALUES(?,?,?)",
                (device_id, ts or time.time(), topic),
            )

    def topic_summary(self, device_id: str, since_ts: float = 0.0) -> dict[str, int]:
        with self._lock:
            rows = self._db.execute(
                "SELECT topic, COUNT(*) FROM topic_log WHERE device_id=? AND ts>=? GROUP BY topic",
                (device_id, since_ts),
            ).fetchall()
        return {t: n for t, n in rows}

    def delete_device_data(self, device_id: str) -> None:
        """Právo na vymazanie (GDPR čl. 17) – zmaže profil aj log tém zariadenia."""
        with self._lock, self._db:
            self._db.execute("DELETE FROM child_profile WHERE device_id=?", (device_id,))
            self._db.execute("DELETE FROM topic_log WHERE device_id=?", (device_id,))
