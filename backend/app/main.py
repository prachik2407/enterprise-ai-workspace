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

from app import auth, config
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
    yield
    engine.dispose()


app = FastAPI(title="Enterprise AI Workspace", version="2.0", lifespan=lifespan)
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


@private.post("/documents/upload", status_code=201)
def upload(
    file: UploadFile, user=Depends(auth.current_user), db: Session = Depends(database)
):
    if (
        db.scalar(
            select(func.count()).select_from(Document).where(Document.owner == user.id)
        )
        >= config.MAX_DOCS
    ):
        raise HTTPException(
            409, f"Limit of {config.MAX_DOCS} files reached. Delete a file first."
        )
    data = file.file.read(config.MAX_UPLOAD + 1)
    if len(data) > config.MAX_UPLOAD:
        raise HTTPException(413, "Choose a file up to 8 MB.")
    name = Path((file.filename or "").replace("\\", "/")).name.strip()
    if len(name) > 200 or any(ord(c) < 32 for c in name):
        raise HTTPException(422, "Use a shorter filename without control characters.")
    try:
        doc = Document(owner=user.id, **parse(name, data))
    except InvalidDocument as exc:
        raise HTTPException(422, str(exc)) from None
    db.add(doc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This file is already in your library.") from None
    return doc.summary()


@private.delete("/documents/{doc_id}", status_code=204)
def remove(
    doc_id: str, user=Depends(auth.current_user), db: Session = Depends(database)
):
    doc = owned(db, user, doc_id)[0]
    if config.SEMANTIC or (config.DATA / "chroma").exists():
        try:
            chroma_store.remove(user.id, doc_id)
        except Exception:
            raise HTTPException(
                503,
                "Vector cleanup failed. Check semantic dependencies before deleting.",
            ) from None
    for exchange in db.scalars(select(Exchange).where(Exchange.owner == user.id)):
        if any(s["document_id"] == doc_id for s in exchange.result["sources"]):
            db.delete(exchange)
    db.delete(doc)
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
    docs = [d for d in samples() if not body.document_id or d.id == body.document_id]
    if not docs:
        raise HTTPException(404, "Sample not found.")
    return pipeline.ask(question_text(body), docs)


@private.post("/chat/ask")
def ask(
    body: Question, user=Depends(auth.current_user), db: Session = Depends(database)
):
    docs = owned(db, user, body.document_id)
    if not docs:
        raise HTTPException(409, "Upload a document before asking a question.")
    q = question_text(body)
    try:
        result = pipeline.ask(q, docs, user.id, config.ENGINE, config.SEMANTIC)
    except Exception as exc:
        # Do not echo exception messages that might contain provider or document data.
        print("Question failed:", type(exc).__name__)
        raise HTTPException(
            502,
            "Check the selected model, connection and semantic settings, or use extract mode with semantic search off.",
        ) from None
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
    rows = db.scalars(
        select(Exchange).where(Exchange.owner == user.id).order_by(Exchange.id)
    )
    return [dict(question=r.question, **r.result) for r in rows]


@private.delete("/chat/history", status_code=204)
def clear(user=Depends(auth.current_user), db: Session = Depends(database)):
    db.execute(delete(Exchange).where(Exchange.owner == user.id))
    db.commit()


app.include_router(api)
if not config.PUBLIC:
    app.include_router(auth.router)
    app.include_router(private)

ui = config.ROOT.parent / "frontend" / "dist"
if ui.is_dir():
    app.mount("/", StaticFiles(directory=ui, html=True), name="frontend")
