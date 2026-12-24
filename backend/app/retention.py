"""Temporary hosted documents. An expired file is never in a new search."""

import logging
import time
from contextlib import contextmanager
from threading import Event, Thread

from sqlalchemy import select, delete
from sqlalchemy.orm import Session, defer

from app import config, limits
from app.ai.vectorstores import chroma_store
from app.database import Document, Exchange, Usage, User, engine


def cutoff():
    return int(time.time()) - config.RETENTION


def remove_document(db, doc):
    if config.SEMANTIC or (config.DATA / "chroma").exists():
        chroma_store.remove(doc.owner, doc.id)
    for exchange in db.scalars(select(Exchange).where(Exchange.owner == doc.owner)):
        if any(s["document_id"] == doc.id for s in exchange.result["sources"]):
            db.delete(exchange)
    db.delete(doc)


def expire(owner=None):
    if not config.PORTFOLIO:
        return
    now = cutoff()
    with Session(engine) as db:
        docs = (
            select(Document)
            .options(defer(Document.chunks), defer(Document.sheet))
            .where(Document.created <= now)
        )
        exchanges = delete(Exchange).where(Exchange.created <= now)
        if owner is not None:
            docs = docs.where(Document.owner == owner)
            exchanges = exchanges.where(Exchange.owner == owner)
        else:
            db.execute(delete(Usage).where(Usage.window < limits.day()))
        for doc in db.scalars(docs.order_by(Document.owner).with_for_update()):
            remove_document(db, doc)
        db.execute(exchanges)
        db.commit()


def lock_owner(db, owner):
    if config.PORTFOLIO:
        if not db.scalar(select(User.id).where(User.id == owner).with_for_update()):
            from fastapi import HTTPException

            raise HTTPException(401, "Please sign in again.")


@contextmanager
def cleanup_worker():
    if not config.PORTFOLIO:
        yield
        return
    expire()
    stop = Event()

    def periodic():
        while not stop.wait(900):
            try:
                expire()
            except Exception as exc:
                logging.warning("Cleanup will retry (%s)", type(exc).__name__)

    thread = Thread(target=periodic, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=3)
