"""Exercise the public router in a new process."""

import os

os.environ.update(
    PUBLIC_DEMO="true",
    ANSWER_MODE="azure",
    SEMANTIC_SEARCH="true",
    PYTHON_DOTENV_DISABLED="1",
)
from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as c:
    status = c.get("/api/v1/health").json()
    assert (
        status["public_demo"]
        and not status["semantic"]
        and status["answer_mode"] == "extract"
    )
    assert len(c.get("/api/v1/demo/documents").json()) == 3
    assert (
        "450,000"
        in c.post("/api/v1/demo/chat/ask", json={"question": "Total revenue"}).json()[
            "answer"
        ]
    )
    schema = c.get("/openapi.json").json()["paths"]
    assert all(
        p.startswith("/api/v1/demo/") or p == "/api/v1/health" for p in schema
    ), schema
print("Public demo passed. Only health and sample routes are registered.")
