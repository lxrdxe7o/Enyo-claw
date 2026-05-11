from __future__ import annotations

import json
from typing import Any, Optional

from app.store.db import get_connection


class VerdictStore:
    def __init__(self, db_path: str, ttl_seconds: int) -> None:
        self._db_path = db_path
        self._ttl_seconds = ttl_seconds

    async def record(self, sha: str, agent: str, verdict: dict[str, Any]) -> None:
        payload = json.dumps(verdict, sort_keys=True)
        async with get_connection(self._db_path) as conn:
            await conn.execute(
                """
                INSERT INTO pr_verdicts (sha, agent, verdict, ts)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(sha, agent) DO UPDATE SET
                    verdict=excluded.verdict,
                    ts=CURRENT_TIMESTAMP
                """,
                (sha, agent, payload),
            )
            await conn.commit()

    async def get_recent(self, sha: str, agent: str) -> Optional[dict[str, Any]]:
        async with get_connection(self._db_path) as conn:
            cur = await conn.execute(
                """
                SELECT verdict FROM pr_verdicts
                WHERE sha = ?
                  AND agent = ?
                  AND ts >= datetime('now', ?)
                """,
                (sha, agent, f"-{self._ttl_seconds} seconds"),
            )
            row = await cur.fetchone()
        return None if row is None else json.loads(row[0])
