from __future__ import annotations

import os
from contextlib import asynccontextmanager

import aiosqlite


SCHEMA = """
CREATE TABLE IF NOT EXISTS pr_verdicts (
    sha     TEXT NOT NULL,
    agent   TEXT NOT NULL,
    verdict TEXT NOT NULL,
    ts      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (sha, agent)
);
CREATE INDEX IF NOT EXISTS pr_verdicts_ts_idx ON pr_verdicts(ts);
"""


async def init_db(path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    async with aiosqlite.connect(path) as conn:
        await conn.executescript(SCHEMA)
        await conn.commit()


@asynccontextmanager
async def get_connection(path: str):
    conn = await aiosqlite.connect(path)
    try:
        await conn.execute("PRAGMA journal_mode=WAL")
        yield conn
    finally:
        await conn.close()
