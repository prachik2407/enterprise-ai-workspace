"""Fresh, namespaced tables avoid changing the old project database."""

import time
import uuid

from sqlalchemy import (
    JSON,
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session

from app.config import DB_URL
from app.ai.tables import numeric_columns

engine = create_engine(DB_URL, pool_pre_ping=True, hide_parameters=True)


class Base(DeclarativeBase):
    pass


def uid():
    return uuid.uuid4().hex


class User(Base):
    __tablename__ = "eaw_users"
    id = Column(String(32), primary_key=True, default=uid)
    full_name = Column(String(100), nullable=False)
    email = Column(String(254), unique=True, nullable=False)
    password_hash = Column(String(240), nullable=False)
    session_id = Column(String(32), default=uid, nullable=False)


class Document(Base):
    __tablename__ = "eaw_documents"
    __table_args__ = (UniqueConstraint("owner", "digest"),)
    id = Column(String(32), primary_key=True, default=uid)
    owner = Column(ForeignKey("eaw_users.id"), index=True, nullable=False)
    filename = Column(String(200), nullable=False)
    digest = Column(String(64), nullable=False)
    size = Column(Integer, nullable=False)
    created = Column(Integer, default=lambda: int(time.time()))
    chunks = Column(JSON, nullable=False)
    sheet = Column(JSON, nullable=True)

    def summary(self):
        return dict(
            id=self.id,
            filename=self.filename,
            size=self.size,
            created=self.created,
            chunks=len(self.chunks),
            columns=numeric_columns(self.sheet),
            rows=len(self.sheet["rows"]) if self.sheet else 0,
        )


class Exchange(Base):
    __tablename__ = "eaw_exchanges"
    id = Column(Integer, primary_key=True, autoincrement=True)
    owner = Column(ForeignKey("eaw_users.id"), index=True, nullable=False)
    question = Column(Text, nullable=False)
    result = Column(JSON, nullable=False)


def database():
    with Session(engine, expire_on_commit=False) as session:
        yield session
