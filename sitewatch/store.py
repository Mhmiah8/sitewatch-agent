"""SQLite storage for watched sites and scan history."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    added_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    scanned_at REAL NOT NULL,
    load_ms REAL NOT NULL,
    total_coverage REAL NOT NULL,
    popups_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scans_site ON scans(site_id, scanned_at);
"""


class Store:
    def __init__(self, path: str | Path = "sitewatch.db"):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def add_site(self, url: str) -> int:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO sites(url, added_at) VALUES (?, ?)", (url, time.time())
        )
        self.conn.commit()
        if cur.lastrowid and cur.rowcount:
            return cur.lastrowid
        return self.conn.execute("SELECT id FROM sites WHERE url = ?", (url,)).fetchone()["id"]

    def sites(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM sites ORDER BY id")]

    def site(self, site_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
        return dict(r) if r else None

    def save_scan(self, site_id: int, scan: dict) -> int:
        cur = self.conn.execute(
            "INSERT INTO scans(site_id, scanned_at, load_ms, total_coverage, popups_json)"
            " VALUES (?, ?, ?, ?, ?)",
            (site_id, scan["scanned_at"], scan["load_ms"], scan["total_coverage"],
             json.dumps(scan["popups"])),
        )
        self.conn.commit()
        return cur.lastrowid

    def history(self, site_id: int, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM scans WHERE site_id = ? ORDER BY scanned_at DESC, id DESC LIMIT ?",
            (site_id, limit),
        ).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            d["popups"] = json.loads(d.pop("popups_json"))
            out.append(d)
        return out
