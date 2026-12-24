"""Run in a separate process. Use a temporary database and a fake Azure reply.
Set TEST_POSTGRES_URL only for an empty, disposable test database.
To exercise the real ONNX model and Chroma cache also set TEST_MINILM=1.
"""

import os
import tempfile
import time
import uuid
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

tmp = tempfile.TemporaryDirectory()
os.environ.update(
    STORAGE_ROOT=tmp.name,
    PORTFOLIO_MODE="true",
    PUBLIC_DEMO="false",
    DATABASE_URL=os.getenv("TEST_POSTGRES_URL", ""),
    REGISTRATION_CODE="",
    SECRET_KEY=uuid.uuid4().hex,
    COOKIE_SECURE="false",
    RENDER="",
    PYTHON_DOTENV_DISABLED="1",
    LANGSMITH_TRACING="false",
    LANGCHAIN_TRACING_V2="false",
    ANSWER_MODE="azure",
    AZURE_OPENAI_API_KEY="placeholder",
    AZURE_OPENAI_ENDPOINT="https://example.openai.azure.com/",
    AZURE_OPENAI_CHAT_DEPLOYMENT="gpt-4.1-mini",
    SEMANTIC_SEARCH=os.getenv("TEST_MINILM", "0"),
    AI_DAILY_LIMIT="50",
)
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from langchain_core.messages import AIMessage
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session
from app.main import app
from app.ai import pipeline
from app.ai.vectorstores import chroma_store
from app import config, limits, retention
from app.database import engine, Document, Exchange, Usage

api = "/api/v1"


def answer(prompt):
    assert "two days per week" in prompt.messages[1].content
    return AIMessage(content="Up to two days per week with approval [1].")


def check():
    u = {
        "full_name": "Test",
        "password": uuid.uuid4().hex,
        "email": uuid.uuid4().hex + "@example.org",
    }
    with (
        TestClient(app) as c,
        patch.object(
            pipeline, "provider", return_value=RunnableLambda(answer)
        ) as provider,
    ):
        health = c.get(api + "/health").json()
        assert health["max_mb"] == 5 and health["max_docs"] == 3 and health["portfolio"]
        assert c.post(api + "/documents/example").status_code == 401
        assert (
            c.post(api + "/demo/chat/ask", json={"question": "annual leave"}).json()[
                "mode"
            ]
            == "Source excerpt"
        )
        assert c.post(api + "/auth/register", json=u).status_code == 201
        assert c.get(api + "/usage").json()["remaining"] == 10
        handbook = c.post(api + "/documents/example").json()
        assert handbook["filename"] == "People handbook.txt"

        def upload(filename, data):
            return c.post(api + "/documents/upload", files={"file": (filename, data)})

        def ask(q):
            return c.post(api + "/chat/ask", json={"question": q})

        assert upload("large.txt", b"a" * (5 * 1024**2 + 1)).status_code == 413
        csv = upload("sales.csv", b"Region,Revenue\nNorth,124000\nSouth,326000")
        assert csv.status_code == 201, csv.text
        assert "450,000" in ask("Total Revenue").json()["answer"]
        assert provider.call_count == 0
        q = "How often can I work from home?"
        result = ask(q)
        assert result.json()["mode"] == "RAG · Azure", result.text
        assert result.json()["sources"][0]["location"] == "Section 2"
        assert c.get(api + "/usage").json()["remaining"] == 9
        with patch.object(config, "DAILY_PER_USER", 1):
            assert "limit" in ask(q).json()["mode"]
        with patch.object(config, "DAILY_GLOBAL", 1):
            assert "Workspace AI limit" in ask(q).json()["mode"]
        assert provider.call_count == 1
        with patch.object(pipeline, "provider", side_effect=TimeoutError):
            assert "Azure unavailable" in ask(q).json()["mode"]
        assert c.get(api + "/usage").json()["remaining"] == 8
        small = upload("notes.txt", b"Product name is Lyra")
        assert small.status_code == 201, small.text
        assert upload("fourth.txt", b"A fourth file").status_code == 409
        assert c.delete(api + "/documents/" + small.json()["id"]).status_code == 204
        assert upload("fourth.txt", b"New text").status_code == 429
        assert c.post(api + "/auth/logout").status_code == 200
        other = {**u, "email": uuid.uuid4().hex + "@example.org"}
        assert c.post(api + "/auth/register", json=other).status_code == 201
        assert c.get(api + "/documents/" + handbook["id"]).status_code == 404
        assert c.get(api + "/chat/history").json() == []
        assert c.get(api + "/usage").json()["remaining"] == 10
        assert c.delete(api + "/account").status_code == 204
        assert c.post(api + "/auth/login", json=other).status_code == 401
        assert c.post(api + "/auth/login", json=u).status_code == 200
        assert c.get(api + "/usage").json()["remaining"] == 8
        assert len(c.get(api + "/chat/history").json()) == 5
        with Session(engine) as db:
            db.execute(
                update(Document)
                .where(Document.id == handbook["id"])
                .values(created=int(time.time()) - 86410)
            )
            db.commit()
        assert c.get(api + "/documents/" + handbook["id"]).status_code == 404
        retention.expire()
        if config.SEMANTIC:
            assert not chroma_store.collection().get(
                where={"document": handbook["id"]}
            )["ids"]
        assert len(c.get(api + "/documents").json()) == 1
        assert len(c.get(api + "/chat/history").json()) == 1
        assert c.delete(api + "/account").status_code == 204
        with Session(engine) as db:
            assert db.scalar(select(func.count()).select_from(Exchange)) == 0
        with patch.object(config, "DAILY_GLOBAL", 5), ThreadPoolExecutor(5) as pool:
            results = list(
                pool.map(lambda i: limits.reserve_ai("race" + str(i)), range(12))
            )
            assert results.count(None) == 3, results
        with Session(engine) as db:
            assert db.get(Usage, ("ai", limits.day())).count == 5
        for _ in range(3):
            limits.throttle("test", 3, "id")
        try:
            limits.throttle("test", 3, "id")
            raise AssertionError("throttle failed")
        except Exception as e:
            assert getattr(e, "status_code", None) == 429
        print(
            "Portfolio checks passed",
            engine.dialect.name,
            "real local embeddings",
            config.SEMANTIC,
        )


if __name__ == "__main__":
    check()
