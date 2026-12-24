"""Small fixed windows, stored in PostgreSQL so restarts cannot reset the budget."""

import time
from collections import Counter
from threading import Lock, BoundedSemaphore
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from app import config
from app.database import engine, Usage


def day():
    return int(time.time()) // 86400 * 86400


def increment(db, bucket, ceiling, window):
    if ceiling <= 0:
        return False
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = insert(Usage).values(bucket=bucket, window=window, count=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Usage.bucket, Usage.window],
        set_={"count": Usage.count + 1},
        where=Usage.count < ceiling,
    ).returning(Usage.count)
    return db.scalar(stmt) is not None


def reserve_ai(owner):
    # Reserve both counters atomically just before dispatch. A timeout can
    # still be billed, so an attempted request keeps its slot even on error.
    window = day()
    with Session(engine) as db:
        if not increment(db, "ai", config.DAILY_GLOBAL, window):
            return "Workspace AI limit reached"
        if not increment(db, "ai:" + owner, config.DAILY_PER_USER, window):
            return "Daily AI limit reached"
        db.commit()
    return None


def remaining(db, owner):
    window = day()

    def left(bucket, limit):
        row = db.get(Usage, (bucket, window))
        return max(0, limit - (row.count if row else 0))

    return dict(
        remaining=min(
            left("ai", config.DAILY_GLOBAL), left("ai:" + owner, config.DAILY_PER_USER)
        ),
        resets_at=window + 86400,
    )


# Single process on Render. A global gate also protects against account cycling.
_lock = Lock()
_window = None
_counts = Counter()
_heavy = BoundedSemaphore(1)


def throttle(kind, limit, identity="", total=60):
    if not config.PORTFOLIO:
        return
    global _window
    minute = int(time.time()) // 60
    with _lock:
        if _window != minute:
            _counts.clear()
            _window = minute
        userkey = (kind, identity)
        if _counts[kind] >= total or _counts[userkey] >= limit:
            raise HTTPException(
                429,
                "Too many requests. Try again in a minute.",
                headers={"Retry-After": "60"},
            )
        _counts[kind] += 1
        _counts[userkey] += 1


@contextmanager
def heavy():
    if not config.PORTFOLIO:
        yield
        return
    if not _heavy.acquire(timeout=4):
        raise HTTPException(429, "The workspace is busy. Try again in a few seconds.")
    try:
        yield
    finally:
        _heavy.release()
