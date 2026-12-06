"""SQLite persistence for MediFlow AI approval queue, audit trail, and data quality status."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .schemas import AuditLogEntry

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = Path(os.environ.get("MEDIFLOW_DB_PATH", str(DB_DIR / "mediflow.db")))


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS item_decisions (
                scenario TEXT NOT NULL,
                item_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                status TEXT NOT NULL,
                approved_quantity INTEGER,
                reason_code TEXT,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (scenario, item_type, item_id)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                item_type TEXT NOT NULL,
                item_id TEXT NOT NULL,
                action TEXT NOT NULL,
                previous_qty INTEGER,
                new_qty INTEGER,
                reason_code TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                notes TEXT,
                scenario TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS anomaly_status (
                anomaly_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def get_decisions_for_scenario(scenario: str) -> Dict[Tuple[str, str], Dict]:
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT item_type, item_id, status, approved_quantity, reason_code FROM item_decisions WHERE scenario = ?",
            (scenario,),
        ).fetchall()
        return {
            (r["item_type"], r["item_id"]): {
                "status": r["status"],
                "approved_quantity": r["approved_quantity"],
                "reason_code": r["reason_code"],
            }
            for r in rows
        }
    finally:
        conn.close()


def save_decision(
    scenario: str,
    item_type: str,
    item_id: str,
    action: str,
    previous_qty: Optional[int],
    new_qty: Optional[int],
    reason_code: str,
    reviewer: str,
    notes: Optional[str] = None,
) -> AuditLogEntry:
    init_db()
    status_map = {"approve": "approved", "edit": "edited", "reject": "rejected"}
    status = status_map[action]
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")

    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO item_decisions (scenario, item_type, item_id, status, approved_quantity, reason_code, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(scenario, item_type, item_id) DO UPDATE SET
                status = excluded.status,
                approved_quantity = excluded.approved_quantity,
                reason_code = excluded.reason_code,
                updated_at = excluded.updated_at
            """,
            (scenario, item_type, item_id, status, new_qty, reason_code, now_iso),
        )
        cur = conn.execute(
            """
            INSERT INTO audit_log (timestamp, item_type, item_id, action, previous_qty, new_qty, reason_code, reviewer, notes, scenario)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (now_iso, item_type, item_id, status, previous_qty, new_qty, reason_code, reviewer, notes, scenario),
        )
        conn.commit()
        entry_id = int(cur.lastrowid)
        return AuditLogEntry(
            id=entry_id,
            timestamp=now_iso,
            item_type=item_type,
            item_id=item_id,
            action=status,
            previous_qty=previous_qty,
            new_qty=new_qty,
            reason_code=reason_code,
            reviewer=reviewer,
            notes=notes,
            scenario=scenario,
        )
    finally:
        conn.close()


def get_audit_log(limit: int = 100) -> List[AuditLogEntry]:
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            AuditLogEntry(
                id=r["id"],
                timestamp=r["timestamp"],
                item_type=r["item_type"],
                item_id=r["item_id"],
                action=r["action"],
                previous_qty=r["previous_qty"],
                new_qty=r["new_qty"],
                reason_code=r["reason_code"],
                reviewer=r["reviewer"],
                notes=r["notes"],
                scenario=r["scenario"],
            )
            for r in rows
        ]
    finally:
        conn.close()


def get_anomaly_statuses() -> Dict[str, str]:
    init_db()
    conn = get_connection()
    try:
        rows = conn.execute("SELECT anomaly_id, status FROM anomaly_status").fetchall()
        return {r["anomaly_id"]: r["status"] for r in rows}
    finally:
        conn.close()


def set_anomaly_status(anomaly_id: str, status: str) -> None:
    init_db()
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO anomaly_status (anomaly_id, status, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(anomaly_id) DO UPDATE SET
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (anomaly_id, status, now_iso),
        )
        conn.commit()
    finally:
        conn.close()


def reset_decisions(scenario: Optional[str] = None) -> None:
    init_db()
    conn = get_connection()
    try:
        if scenario:
            conn.execute("DELETE FROM item_decisions WHERE scenario = ?", (scenario,))
        else:
            conn.execute("DELETE FROM item_decisions")
            conn.execute("DELETE FROM audit_log")
            conn.execute("DELETE FROM anomaly_status")
        conn.commit()
    finally:
        conn.close()
