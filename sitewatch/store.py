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
    added_at REAL NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    section TEXT NOT NULL DEFAULT ''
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
        # Databases made before sites had a name, source and section.
        have = {r["name"] for r in self.conn.execute("PRAGMA table_info(sites)")}
        for col in ("name", "source", "section"):
            if col not in have:
                self.conn.execute(f"ALTER TABLE sites ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")

    def add_site(self, url: str, name: str = "", source: str = "", section: str = "") -> int:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO sites(url, added_at, name, source, section) VALUES (?, ?, ?, ?, ?)",
            (url, time.time(), name, source, section),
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

    def history(self, site_id: int, limit: int | None = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM scans WHERE site_id = ? ORDER BY scanned_at DESC, id DESC LIMIT ?",
            (site_id, -1 if limit is None else limit),
        ).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            d["popups"] = json.loads(d.pop("popups_json"))
            out.append(d)
        return out
