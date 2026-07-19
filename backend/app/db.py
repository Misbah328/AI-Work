"""
Persistence + tamper-evident ledger -- doc §8. For a single-controlling-org
deployment the doc explicitly recommends *not* using blockchain: "append-only
log + Merkle tree, periodically root-hashed" is the right tool, with a public
chain anchor only if third-party-verifiable proof is required. This module
implements that recommended tier: SQLite for operational data (brands,
enrollments, scans) plus a simple hash-chained ledger table (each entry's
hash covers its own payload + the previous entry's hash) so any retroactive
edit to ledger history is detectable by recomputing the chain.
"""
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from threading import Lock

DB_PATH = Path(__file__).parent.parent / "dnagen.sqlite3"
_lock = Lock()


def _conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with _lock, _conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS brands (
                brand_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS enrollments (
                uid TEXT PRIMARY KEY,
                brand_id INTEGER NOT NULL,
                sku_id INTEGER NOT NULL,
                sku_name TEXT NOT NULL,
                batch_id INTEGER NOT NULL,
                batch_label TEXT NOT NULL,
                unit_serial INTEGER NOT NULL,
                mac4 INTEGER NOT NULL,
                signature TEXT NOT NULL,
                cdp_reference TEXT NOT NULL,
                reference_thumb_path TEXT NOT NULL,
                psnr REAL,
                ssim REAL,
                revoked INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS scans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid TEXT,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                signals_json TEXT NOT NULL,
                explanation_json TEXT NOT NULL,
                location TEXT,
                created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                data_json TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                hash TEXT NOT NULL,
                created_at REAL NOT NULL
            );
            """
        )


def append_ledger(event_type: str, data: dict) -> str:
    with _lock, _conn() as conn:
        row = conn.execute("SELECT hash FROM ledger ORDER BY id DESC LIMIT 1").fetchone()
        prev_hash = row["hash"] if row else "0" * 64
        created_at = time.time()
        data_json = json.dumps(data, sort_keys=True)
        payload = f"{event_type}|{data_json}|{prev_hash}|{created_at}".encode()
        h = hashlib.sha256(payload).hexdigest()
        conn.execute(
            "INSERT INTO ledger (event_type, data_json, prev_hash, hash, created_at) VALUES (?,?,?,?,?)",
            (event_type, data_json, prev_hash, h, created_at),
        )
        return h


def verify_ledger() -> dict:
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM ledger ORDER BY id ASC").fetchall()
    prev_hash = "0" * 64
    for row in rows:
        payload = f"{row['event_type']}|{row['data_json']}|{prev_hash}|{row['created_at']}".encode()
        expected = hashlib.sha256(payload).hexdigest()
        if expected != row["hash"] or row["prev_hash"] != prev_hash:
            return {"valid": False, "broken_at_id": row["id"], "total_entries": len(rows)}
        prev_hash = row["hash"]
    return {"valid": True, "broken_at_id": None, "total_entries": len(rows)}


def create_brand(name: str) -> int:
    with _lock, _conn() as conn:
        existing = conn.execute("SELECT brand_id FROM brands WHERE name = ?", (name,)).fetchone()
        if existing:
            return existing["brand_id"]
        cur = conn.execute(
            "INSERT INTO brands (brand_id, name, created_at) VALUES ((SELECT COALESCE(MAX(brand_id),0)+1 FROM brands), ?, ?)",
            (name, time.time()),
        )
        return cur.lastrowid or conn.execute("SELECT brand_id FROM brands WHERE name=?", (name,)).fetchone()["brand_id"]


def list_brands() -> list:
    with _conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM brands ORDER BY brand_id").fetchall()]


def next_sku_id(brand_id: int) -> int:
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(DISTINCT sku_id) as c FROM enrollments WHERE brand_id = ?", (brand_id,)
        ).fetchone()
        return (row["c"] or 0) + 1


def next_batch_id(brand_id: int, sku_id: int) -> int:
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(DISTINCT batch_id) as c FROM enrollments WHERE brand_id = ? AND sku_id = ?",
            (brand_id, sku_id),
        ).fetchone()
        return (row["c"] or 0) + 1


def next_unit_serial(brand_id: int, sku_id: int, batch_id: int) -> int:
    with _conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) as c FROM enrollments WHERE brand_id=? AND sku_id=? AND batch_id=?",
            (brand_id, sku_id, batch_id),
        ).fetchone()
        return (row["c"] or 0) + 1


def save_enrollment(rec: dict):
    with _lock, _conn() as conn:
        conn.execute(
            """INSERT INTO enrollments
               (uid, brand_id, sku_id, sku_name, batch_id, batch_label, unit_serial, mac4,
                signature, cdp_reference, reference_thumb_path, psnr, ssim, revoked, created_at)
               VALUES (:uid,:brand_id,:sku_id,:sku_name,:batch_id,:batch_label,:unit_serial,:mac4,
                       :signature,:cdp_reference,:reference_thumb_path,:psnr,:ssim,0,:created_at)""",
            rec,
        )


def get_enrollment(uid_str: str):
    with _conn() as conn:
        row = conn.execute("SELECT * FROM enrollments WHERE uid = ?", (uid_str,)).fetchone()
        return dict(row) if row else None


def list_enrollments() -> list:
    with _conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM enrollments ORDER BY created_at DESC").fetchall()]


def revoke_enrollment(uid_str: str):
    with _lock, _conn() as conn:
        conn.execute("UPDATE enrollments SET revoked = 1 WHERE uid = ?", (uid_str,))


def save_scan(uid_str, verdict, confidence, signals, explanation, location) -> dict:
    with _lock, _conn() as conn:
        created_at = time.time()
        cur = conn.execute(
            """INSERT INTO scans (uid, verdict, confidence, signals_json, explanation_json, location, created_at)
               VALUES (?,?,?,?,?,?,?)""",
            (uid_str, verdict, confidence, json.dumps(signals), json.dumps(explanation), location, created_at),
        )
        return {"id": cur.lastrowid, "created_at": created_at}


def recent_scans_for_uid(uid_str: str, limit: int = 5) -> list:
    with _conn() as conn:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM scans WHERE uid = ? ORDER BY created_at DESC LIMIT ?", (uid_str, limit)
            ).fetchall()
        ]


def list_scans(limit: int = 200) -> list:
    with _conn() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM scans ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()]


def stats() -> dict:
    with _conn() as conn:
        total_scans = conn.execute("SELECT COUNT(*) c FROM scans").fetchone()["c"]
        by_verdict = {
            r["verdict"]: r["c"]
            for r in conn.execute("SELECT verdict, COUNT(*) c FROM scans GROUP BY verdict").fetchall()
        }
        total_enrollments = conn.execute("SELECT COUNT(*) c FROM enrollments").fetchone()["c"]
        total_brands = conn.execute("SELECT COUNT(*) c FROM brands").fetchone()["c"]
        return {
            "total_scans": total_scans,
            "by_verdict": by_verdict,
            "total_enrollments": total_enrollments,
            "total_brands": total_brands,
        }
