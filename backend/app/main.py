import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth, config, limits, retention
from app.ai import pipeline
from app.ai.vectorstores import chroma_store
from app.database import Base, Document, Exchange, database, engine
from app.parsers import InvalidDocument, parse


@lru_cache(maxsize=1)
def samples():
    return [
        Document(
            id=f"sample-{i}", owner="demo", created=0, **parse(p.name, p.read_bytes())
        )
        for i, p in enumerate(
            config.ROOT / "samples" / name
            for name in (
                "People handbook.txt",
                "Quarterly sales.csv",
                "Travel policy.txt",
            )
        )
    ]


@asynccontextmanager
async def lifespan(app):
    if not config.PUBLIC:
        Base.metadata.create_all(engine)
    samples()
    if config.PORTFOLIO and config.SEMANTIC:
        chroma_store.model()
        chroma_store.collection()
    with retention.cleanup_worker():
        yield
    engine.dispose()


app = FastAPI(title="Enterprise AI Workspace", version="3.0", lifespan=lifespan)
private = APIRouter(prefix="/api/v1")
api = APIRouter(prefix="/api/v1")


@app.middleware("http")
async def headers(request: Request, call_next):
    if request.method in {"POST", "PATCH", "DELETE", "PUT"}:
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse(
                {"detail": "Cross-site request refused."}, status_code=403
            )
        size = request.headers.get(
            "content-length", "0" if request.method == "DELETE" else ""
        )
        limit = (
            config.MAX_UPLOAD + 64000 if request.url.path.endswith("/upload") else 32000
        )
        if not size.isdigit() or int(size) > limit:
            return JSONResponse(
                {"detail": "Invalid size or request too large."}, status_code=413
            )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        {
            "detail": "Check the details you entered, including the email and password length."
        },
        status_code=422,
    )


@api.get("/health")
def health():
    return dict(
        status="ok",
        portfolio=config.PORTFOLIO,
        max_docs=config.MAX_DOCS,
        retention_hours=config.RETENTION // 3600 if config.PORTFOLIO else None,
        daily_ai_limit=config.DAILY_PER_USER if config.PORTFOLIO else None,
        public_demo=config.PUBLIC,
        invite_required=not config.PUBLIC and bool(config.INVITE),
        answer_mode=config.ENGINE,
        semantic=config.SEMANTIC,
        max_mb=config.MAX_UPLOAD // 1024**2,
    )


def owned(db, user, doc_id=None):
    statement = (
        select(Document)
        .where(Document.owner == user.id)
        .order_by(Document.created.desc())
    )
    if config.PORTFOLIO:
        statement = statement.where(Document.created > retention.cutoff())
    if doc_id:
        statement = statement.where(Document.id == doc_id)
    docs = list(db.scalars(statement))
    if doc_id and not docs:
        raise HTTPException(404, "Document not found.")
    return docs


@api.get("/demo/documents")
def demo_documents():
    return [d.summary() for d in samples()]


@private.get("/documents")
def list_documents(user=Depends(auth.current_user), db: Session = Depends(database)):
    return [doc.summary() for doc in owned(db, user)]


def preview(doc, page):
    start = (page - 1) * 12
    return dict(**doc.summary(), passages=doc.chunks[start : start + 12], page=page)


@api.get("/demo/documents/{doc_id}")
def demo_preview(doc_id: str, page: int = 1):
    for doc in samples():
        if doc.id == doc_id:
            return preview(doc, max(1, page))
    raise HTTPException(404, "Document not found.")


@private.get("/documents/{doc_id}")
def read(
    doc_id: str,
    page: int = 1,
    user=Depends(auth.current_user),
    db: Session = Depends(database),
):
    return preview(owned(db, user, doc_id)[0], max(1, page))


def parse_upload(name, data):
    if not config.PORTFOLIO or sys.platform != "linux":
        return parse(name, data)
    try:
        worker = subprocess.run(
            [sys.executable, "-m", "app.parse_worker", name],
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=22,
            check=True,
            cwd=config.ROOT,
            env={
                k: os.environ[k]
                for k in ("PATH", "LANG", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")
                if k in os.environ
            },
        )
        result = json.loads(worker.stdout)
    except (subprocess.SubprocessError, ValueError):
        raise InvalidDocument(
            "Could not process this file within the demo limits. Try a smaller file."
        ) from None
    if "error" in result:
        raise InvalidDocument(result["error"])
    return result


def add_document(name, data, user, db, example=False):
    limits.throttle("upload", 5, user.id, 15)
    if len(data) > config.MAX_UPLOAD:
        raise HTTPException(
            413, f"Choose a file up to {config.MAX_UPLOAD // 1024**2} MB."
        )
    if not name or len(name) > 200 or any(ord(c) < 32 for c in name):
        raise HTTPException(422, "Use a shorter filename without control characters.")
    with limits.heavy():
        if config.PORTFOLIO:
            db.commit()
            retention.expire(user.id)
        try:
            parsed = parse(name, data) if example else parse_upload(name, data)
        except InvalidDocument as exc:
            raise HTTPException(422, str(exc)) from None
        retention.lock_owner(db, user.id)
        if (
            db.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.owner == user.id)
            )
            >= config.MAX_DOCS
        ):
            raise HTTPException(
                409, f"Limit of {config.MAX_DOCS} files reached. Delete a file first."
            )
        if config.PORTFOLIO:
            window = limits.day()
            if not limits.increment(db, "files", 60, window) or not limits.increment(
                db, "files:" + user.id, 3, window
            ):
                raise HTTPException(
                    429, "Daily upload limit reached. Try again after midnight UTC."
                )
        doc = Document(owner=user.id, **parsed)
        db.add(doc)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This file is already in your library.") from None
    return doc.summary()


@private.post("/documents/upload", status_code=201)
def upload(
    file: UploadFile, user=Depends(auth.current_user), db: Session = Depends(database)
):
    name = Path((file.filename or "").replace(chr(92), "/")).name.strip()
    return add_document(name, file.file.read(config.MAX_UPLOAD + 1), user, db)


@private.post("/documents/example", status_code=201)
def example(user=Depends(auth.current_user), db: Session = Depends(database)):
    file = config.ROOT / "samples" / "People handbook.txt"
    return add_document(file.name, file.read_bytes(), user, db, True)


@private.get("/usage")
def usage(user=Depends(auth.current_user), db: Session = Depends(database)):
    return limits.remaining(db, user.id) if config.PORTFOLIO else {"remaining": None}


@private.delete("/documents/{doc_id}", status_code=204)
def remove(
    doc_id: str, user=Depends(auth.current_user), db: Session = Depends(database)
):
    with limits.heavy():
        retention.lock_owner(db, user.id)
        doc = owned(db, user, doc_id)[0]
        try:
            retention.remove_document(db, doc)
        except Exception:
            raise HTTPException(
                503, "Cleanup failed. Try again before deleting."
            ) from None
        db.commit()


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    document_id: str | None = Field(default=None, max_length=50)


def question_text(body):
    if not body.question.strip() or "\x00" in body.question:
        raise HTTPException(422, "Enter a question.")
    return body.question.strip()


@api.post("/demo/chat/ask")
def demo(body: Question):
    limits.throttle("samples", 60)
    docs = [d for d in samples() if not body.document_id or d.id == body.document_id]
    if not docs:
        raise HTTPException(404, "Sample not found.")
    return pipeline.ask(question_text(body), docs)


@private.post("/chat/ask")
def ask(
    body: Question, user=Depends(auth.current_user), db: Session = Depends(database)
):
    limits.throttle("question", 10, user.id, 40)
    q = question_text(body)
    with limits.heavy():
        retention.lock_owner(db, user.id)
        docs = owned(db, user, body.document_id)
        if not docs:
            raise HTTPException(409, "Upload a document before asking a question.")
        try:
            result = pipeline.ask(q, docs, user.id, config.ENGINE, config.SEMANTIC)
        except HTTPException:
            raise
        except Exception as exc:
            print("Question failed", type(exc).__name__)
            raise HTTPException(
                502, "The workspace could not process the question. Try again."
            ) from None
        if config.PORTFOLIO and any(doc.created <= retention.cutoff() for doc in docs):
            raise HTTPException(409, "A file expired. Refresh the workspace.")
        db.add(Exchange(owner=user.id, question=q, result=result))
        db.flush()
        older = (
            select(Exchange.id)
            .where(Exchange.owner == user.id)
            .order_by(Exchange.id.desc())
            .offset(50)
        )
        db.execute(delete(Exchange).where(Exchange.id.in_(older)))
        db.commit()
    return result


@private.get("/chat/history")
def history(user=Depends(auth.current_user), db: Session = Depends(database)):
    if config.PORTFOLIO:
        db.commit()
        retention.expire(user.id)
    rows = db.scalars(
        select(Exchange).where(Exchange.owner == user.id).order_by(Exchange.id)
    )
    return [dict(question=r.question, **r.result) for r in rows]


@private.delete("/chat/history", status_code=204)
def clear(user=Depends(auth.current_user), db: Session = Depends(database)):
    db.execute(delete(Exchange).where(Exchange.owner == user.id))
    db.commit()


@private.delete("/account", status_code=204)
def delete_account(user=Depends(auth.current_user), db: Session = Depends(database)):
    with limits.heavy():
        retention.lock_owner(db, user.id)
        for doc in db.scalars(select(Document).where(Document.owner == user.id)):
            retention.remove_document(db, doc)
        db.execute(delete(Exchange).where(Exchange.owner == user.id))
        db.flush()
        db.delete(user)
        db.commit()


app.include_router(api)
if not config.PUBLIC:
    app.include_router(auth.router)
    app.include_router(private)

ui = config.ROOT.parent / "frontend" / "dist"
if ui.is_dir():
    app.mount("/", StaticFiles(directory=ui, html=True), name="frontend")
