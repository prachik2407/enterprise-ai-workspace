"""Only the backend reads .env. No model key is needed to start."""

import os
from pathlib import Path
from secrets import token_urlsafe

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", encoding="utf-8-sig")


def enabled(name):
    return os.getenv(name, "").lower() in {"1", "true", "yes"}


PUBLIC = enabled("PUBLIC_DEMO")
SECURE = enabled("COOKIE_SECURE")
ENGINE = "extract" if PUBLIC else os.getenv("ANSWER_MODE", "extract").strip().lower()
SEMANTIC = not PUBLIC and enabled("SEMANTIC_SEARCH")
if ENGINE not in {"extract", "azure", "ollama"}:
    raise RuntimeError("ANSWER_MODE must be extract, azure or ollama")
if ENGINE == "azure":
    required = (
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_CHAT_DEPLOYMENT",
    )
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise RuntimeError("Missing in backend/.env: " + ", ".join(missing))
INVITE = os.getenv("REGISTRATION_CODE", "")
if (
    not PUBLIC
    and os.getenv("RENDER")
    and (len(INVITE) < 16 or not os.getenv("SECRET_KEY") or not SECURE)
):
    raise RuntimeError(
        "For private accounts on Render, set a registration code (16+ characters), SECRET_KEY and secure cookies."
    )
DATA = Path(os.getenv("STORAGE_ROOT") or ROOT / "storage").resolve()
DATA.mkdir(parents=True, exist_ok=True)
SECRET = os.getenv("SECRET_KEY") or token_urlsafe(48)
if len(SECRET) < 32:
    raise RuntimeError(
        "SECRET_KEY must contain at least 32 characters. Leave blank for local use."
    )
DB_URL = os.getenv("DATABASE_URL") or f"sqlite:///{(DATA / 'workspace.db').as_posix()}"
if DB_URL.startswith(("postgres://", "postgresql://")):
    DB_URL = "postgresql+psycopg://" + DB_URL.split("://", 1)[1]
MAX_UPLOAD = 8 * 1024 * 1024
MAX_DOCS = 15
SESSION_SECONDS = 8 * 3600
COOKIE = "eaw_session"
