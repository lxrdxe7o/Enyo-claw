import asyncio
import json
import time

import pytest

from app.store.db import init_db, get_connection
from app.store.verdicts import VerdictStore


pytestmark = pytest.mark.asyncio


async def test_init_db_creates_pr_verdicts_table(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    async with get_connection(str(db)) as conn:
        cur = await conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pr_verdicts'"
        )
        rows = await cur.fetchall()
    assert rows == [("pr_verdicts",)]


async def test_record_and_lookup_round_trip(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=86400)

    verdict = {"severity": "HIGH", "findings": [{"line": 1, "description": "x"}]}
    await store.record("abc123", "security", verdict)

    cached = await store.get_recent("abc123", "security")
    assert cached == verdict


async def test_get_recent_returns_none_for_missing(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=86400)

    assert await store.get_recent("never-seen", "security") is None


async def test_get_recent_skips_expired(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=1)

    await store.record("sha", "triage", {"label": "size/S"})
    # Manually age the row beyond TTL.
    async with get_connection(str(db)) as conn:
        await conn.execute(
            "UPDATE pr_verdicts SET ts = datetime('now', '-2 seconds')"
        )
        await conn.commit()

    assert await store.get_recent("sha", "triage") is None


async def test_record_overwrites_same_sha_agent_pair(tmp_path):
    db = tmp_path / "s.db"
    await init_db(str(db))
    store = VerdictStore(str(db), ttl_seconds=86400)

    await store.record("sha", "security", {"v": 1})
    await store.record("sha", "security", {"v": 2})
    cached = await store.get_recent("sha", "security")
    assert cached == {"v": 2}
