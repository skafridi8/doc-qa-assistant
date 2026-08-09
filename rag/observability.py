"""Log every question to SQLite for debugging and audit.

A RAG system that cannot show why it said something is not auditable, and "the
answer looked wrong" is impossible to investigate without the retrieved chunks
that produced it. Every query is recorded with what was retrieved and at what
score, what was answered, how long it took, and what it cost in tokens.

SQLite because it is a single file with no service to run -- the point is that the
audit trail exists, not that it scales.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from rag import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS query_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp      TEXT    NOT NULL,
    question       TEXT    NOT NULL,
    provider       TEXT,
    model          TEXT,
    top_k          INTEGER,
    retrieved      TEXT,           -- JSON: source, heading, score per chunk
    answer         TEXT,
    citations      TEXT,           -- JSON: cited block numbers
    abstained      INTEGER NOT NULL DEFAULT 0,
    latency_ms     INTEGER,
    input_tokens   INTEGER DEFAULT 0,
    output_tokens  INTEGER DEFAULT 0,
    error          TEXT
);
CREATE INDEX IF NOT EXISTS idx_query_log_timestamp ON query_log(timestamp);
"""


@contextmanager
def _connect(db_path: Path | None = None):
    path = Path(db_path) if db_path else config.OBSERVABILITY_DB
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def init_db(db_path: Path | None = None) -> None:
    """Create the log table if it does not exist. Safe to call on every startup."""
    with _connect(db_path) as connection:
        connection.executescript(SCHEMA)


def log_query(
    question: str,
    *,
    provider: str = "",
    model: str = "",
    top_k: int = 0,
    retrieved: list[dict] | None = None,
    answer: str = "",
    citations: list[int] | None = None,
    abstained: bool = False,
    latency_ms: int = 0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    error: str | None = None,
    db_path: Path | None = None,
) -> int:
    """Record one query. Returns the row id.

    Logging must never be the reason a user's question fails, so a failure to
    write is swallowed and reported as row 0 rather than raised.
    """
    try:
        with _connect(db_path) as connection:
            cursor = connection.execute(
                """
                INSERT INTO query_log (
                    timestamp, question, provider, model, top_k, retrieved,
                    answer, citations, abstained, latency_ms,
                    input_tokens, output_tokens, error
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    question,
                    provider,
                    model,
                    top_k,
                    json.dumps(retrieved or []),
                    answer,
                    json.dumps(citations or []),
                    int(abstained),
                    latency_ms,
                    input_tokens,
                    output_tokens,
                    error,
                ),
            )
            return cursor.lastrowid or 0
    except sqlite3.Error:
        return 0


def recent_queries(limit: int = 20, db_path: Path | None = None) -> list[dict]:
    """Return the most recent queries, newest first."""
    try:
        with _connect(db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM query_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
    except sqlite3.Error:
        return []

    results = []
    for row in rows:
        record = dict(row)
        record["retrieved"] = json.loads(record["retrieved"] or "[]")
        record["citations"] = json.loads(record["citations"] or "[]")
        record["abstained"] = bool(record["abstained"])
        results.append(record)
    return results


def summary(db_path: Path | None = None) -> dict:
    """Aggregate stats across all logged queries."""
    try:
        with _connect(db_path) as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*)                       AS total_queries,
                    COALESCE(SUM(abstained), 0)    AS abstentions,
                    COALESCE(SUM(error IS NOT NULL), 0) AS errors,
                    COALESCE(AVG(latency_ms), 0)   AS avg_latency_ms,
                    COALESCE(MAX(latency_ms), 0)   AS max_latency_ms,
                    COALESCE(SUM(input_tokens), 0) AS total_input_tokens,
                    COALESCE(SUM(output_tokens), 0) AS total_output_tokens
                FROM query_log
                """
            ).fetchone()
    except sqlite3.Error:
        return {}

    stats = dict(row)
    stats["avg_latency_ms"] = round(stats["avg_latency_ms"], 1)
    return stats
