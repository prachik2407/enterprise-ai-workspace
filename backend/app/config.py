"""Keep sample-only, hosted portfolio and local settings separate."""

import os
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urlsplit, parse_qs

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env", encoding="utf-8-sig")


def enabled(name):
    return os.getenv(name, "").lower() in {"1", "true", "yes"}


HOSTED = enabled("RENDER")
PUBLIC = enabled("PUBLIC_DEMO")
PORTFOLIO = not PUBLIC and (HOSTED or enabled("PORTFOLIO_MODE"))
SECURE = enabled("COOKIE_SECURE")
INVITE = os.getenv("REGISTRATION_CODE", "")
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
        raise RuntimeError("Missing Azure settings " + ", ".join(missing))
    url = urlsplit(os.environ["AZURE_OPENAI_ENDPOINT"].strip())
    if (
        url.scheme != "https"
        or not url.hostname
        or not url.hostname.endswith((".openai.azure.com", ".services.ai.azure.com"))
        or url.username
        or url.query
        or url.fragment
        or url.path.rstrip("/") not in ("", "/openai/v1")
    ):
        raise RuntimeError("Use the HTTPS Azure OpenAI resource endpoint.")

DATA = Path(os.getenv("STORAGE_ROOT") or ROOT / "storage").resolve()
DATA.mkdir(parents=True, exist_ok=True)
SECRET = os.getenv("SECRET_KEY") or token_urlsafe(48)
if len(SECRET) < 32:
    raise RuntimeError("SECRET_KEY must contain at least 32 characters.")
# Keep the demo entirely separate from existing private/local accounts.
DB_URL = (
    os.getenv("DATABASE_URL") if not PUBLIC else None
) or f"sqlite:///{DATA / ('portfolio.db' if PORTFOLIO else 'workspace.db')}"
if DB_URL.startswith(("postgres://", "postgresql://")):
    DB_URL = "postgresql+psycopg://" + DB_URL.split("://", 1)[1]
if HOSTED and PORTFOLIO:
    if not SECURE or not os.getenv("SECRET_KEY"):
        raise RuntimeError(
            "Configure SECRET_KEY and secure cookies before enabling accounts."
        )
    if not enabled("ALLOW_SIGNUPS") and not INVITE:
        raise RuntimeError("Set ALLOW_SIGNUPS=true or provide a registration code.")
    if INVITE and len(INVITE) < 16:
        raise RuntimeError("Registration codes must be at least 16 characters long.")
    if not DB_URL.startswith("postgresql+psycopg://") or parse_qs(
        urlsplit(DB_URL).query
    ).get("sslmode", [""])[0] not in {"require", "verify-ca", "verify-full"}:
        raise RuntimeError(
            "Configure a separate TLS PostgreSQL DATABASE_URL before enabling the portfolio."
        )
    if ENGINE != "azure" or not SEMANTIC:
        raise RuntimeError(
            "The hosted portfolio requires ANSWER_MODE=azure and SEMANTIC_SEARCH=true."
        )
MAX_UPLOAD = (5 if PORTFOLIO else 8) * 1024**2
MAX_DOCS = 3 if PORTFOLIO else 15
SESSION_SECONDS = 8 * 3600
COOKIE = "eaw_session"
DAILY_PER_USER = 10
DAILY_GLOBAL = int(os.getenv("AI_DAILY_LIMIT", "50")) if PORTFOLIO else 0
if not 0 <= DAILY_GLOBAL <= 500:
    raise RuntimeError("AI_DAILY_LIMIT must be in the range 0 to 500.")
RETENTION = 24 * 3600
