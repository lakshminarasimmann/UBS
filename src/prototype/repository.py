from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .models import ExceptionCase


class CaseRepository:
    def __init__(self, db_path: str = "prototype_cases.db") -> None:
        self.db_path = Path(db_path)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    payment_id TEXT NOT NULL,
                    scenario_name TEXT,
                    decision_action TEXT,
                    status TEXT,
                    created_at TEXT,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_case(self, case: ExceptionCase, scenario_name: str | None = None) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO cases (
                    case_id, payment_id, scenario_name, decision_action, status, created_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    case.case_id,
                    case.payment_event.payment_id,
                    scenario_name,
                    case.decision.action.value if case.decision else None,
                    case.status.value,
                    case.created_at,
                    json.dumps(case.to_dict()),
                ),
            )
            conn.commit()

    def list_cases(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            cursor = conn.execute(
                """
                SELECT case_id, payment_id, scenario_name, decision_action, status, created_at
                FROM cases
                ORDER BY created_at DESC
                """
            )
            rows = cursor.fetchall()
        return [
            {
                "case_id": row[0],
                "payment_id": row[1],
                "scenario_name": row[2],
                "decision_action": row[3],
                "status": row[4],
                "created_at": row[5],
            }
            for row in rows
        ]

    def get_case_payload(self, case_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            cursor = conn.execute("SELECT payload_json FROM cases WHERE case_id = ?", (case_id,))
            row = cursor.fetchone()
        if not row:
            return None
        return json.loads(row[0])
