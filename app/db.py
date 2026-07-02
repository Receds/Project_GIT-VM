"""Tiny SQLite data layer (stdlib only, no ORM)."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from . import config


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    """Create tables if they don't exist."""
    conn = _connect()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT UNIQUE NOT NULL,
            full_name     TEXT NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL,
            role          TEXT NOT NULL DEFAULT 'student',
            created_at    TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS requests (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id       INTEGER NOT NULL REFERENCES users(id),
            preset_id     TEXT NOT NULL,
            worker_count  INTEGER NOT NULL DEFAULT 1,
            ssh_key       TEXT NOT NULL,
            purpose       TEXT NOT NULL DEFAULT '',
            start_date    TEXT NOT NULL,
            end_date      TEXT NOT NULL,
            status        TEXT NOT NULL DEFAULT 'pending',
            decided_by    INTEGER REFERENCES users(id),
            deny_reason   TEXT NOT NULL DEFAULT '',
            bastion_ip    TEXT NOT NULL DEFAULT '',
            worker_ips    TEXT NOT NULL DEFAULT '',
            tf_log        TEXT NOT NULL DEFAULT '',
            created_at    TEXT NOT NULL,
            updated_at    TEXT NOT NULL
        );
        """
    )
    conn.commit()
    conn.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --- Users ---------------------------------------------------------------

def create_user(username: str, full_name: str, password_hash: str, role: str) -> int:
    conn = _connect()
    cur = conn.execute(
        "INSERT INTO users (username, full_name, password_hash, role, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (username, full_name, password_hash, role, now_iso()),
    )
    conn.commit()
    uid = cur.lastrowid
    conn.close()
    return uid


def get_user_by_username(username: str) -> Optional[sqlite3.Row]:
    conn = _connect()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return row


def get_user(user_id: int) -> Optional[sqlite3.Row]:
    conn = _connect()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return row


def list_users() -> list:
    conn = _connect()
    rows = conn.execute("SELECT * FROM users ORDER BY role, username").fetchall()
    conn.close()
    return rows


def set_user_role(user_id: int, role: str) -> None:
    conn = _connect()
    conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    conn.commit()
    conn.close()


def user_count() -> int:
    conn = _connect()
    n = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
    conn.close()
    return n


# --- Requests ------------------------------------------------------------

def create_request(user_id, preset_id, worker_count, ssh_key, purpose,
                    start_date, end_date) -> int:
    conn = _connect()
    ts = now_iso()
    cur = conn.execute(
        "INSERT INTO requests (user_id, preset_id, worker_count, ssh_key, purpose, "
        "start_date, end_date, status, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
        (user_id, preset_id, worker_count, ssh_key, purpose,
         start_date, end_date, ts, ts),
    )
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return rid


def get_request(req_id: int) -> Optional[sqlite3.Row]:
    conn = _connect()
    row = conn.execute(
        "SELECT r.*, u.username AS requester, u.full_name AS requester_name "
        "FROM requests r JOIN users u ON u.id = r.user_id WHERE r.id = ?",
        (req_id,),
    ).fetchone()
    conn.close()
    return row


def list_requests_for_user(user_id: int) -> list:
    conn = _connect()
    rows = conn.execute(
        "SELECT r.*, u.username AS requester, u.full_name AS requester_name "
        "FROM requests r JOIN users u ON u.id = r.user_id "
        "WHERE r.user_id = ? ORDER BY r.created_at DESC",
        (user_id,),
    ).fetchall()
    conn.close()
    return rows


def list_all_requests() -> list:
    conn = _connect()
    rows = conn.execute(
        "SELECT r.*, u.username AS requester, u.full_name AS requester_name "
        "FROM requests r JOIN users u ON u.id = r.user_id "
        "ORDER BY CASE r.status WHEN 'pending' THEN 0 ELSE 1 END, r.created_at DESC"
    ).fetchall()
    conn.close()
    return rows


def list_requests_by_status(status: str) -> list:
    conn = _connect()
    rows = conn.execute(
        "SELECT * FROM requests WHERE status = ?", (status,)
    ).fetchall()
    conn.close()
    return rows


def update_request(req_id: int, **fields) -> None:
    if not fields:
        return
    fields["updated_at"] = now_iso()
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn = _connect()
    conn.execute(f"UPDATE requests SET {cols} WHERE id = ?",
                 (*fields.values(), req_id))
    conn.commit()
    conn.close()
