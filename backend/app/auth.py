"""Same-origin HTTP-only JWT cookie. Logging out invalidates the current session."""

import hashlib
import hmac
import os
import time

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config, limits
from app.database import User, database, uid

router = APIRouter(prefix="/api/v1/auth", tags=["Account"])


class Login(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Register(Login):
    code: str = Field(default="", max_length=200)
    full_name: str = Field(min_length=1, max_length=100)


def password_hash(password: str, salt=None) -> str:
    salt = salt or os.urandom(16)
    with limits.heavy():
        key = hashlib.scrypt(
            password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2
        )
    return salt.hex() + "." + key.hex()


def profile(user):
    return {"id": user.id, "full_name": user.full_name, "email": user.email}


def current_user(request: Request, db: Session = Depends(database)):
    error = HTTPException(401, "Please sign in again.")
    try:
        token = jwt.decode(
            request.cookies.get(config.COOKIE, ""),
            config.SECRET,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "jti"]},
        )
    except jwt.InvalidTokenError:
        raise error from None
    user = db.get(User, token["sub"])
    if not user or token["jti"] != user.session_id:
        raise error
    return user


def start_session(user, response):
    payload = {
        "sub": user.id,
        "jti": user.session_id,
        "exp": int(time.time()) + config.SESSION_SECONDS,
    }
    token = jwt.encode(payload, config.SECRET, algorithm="HS256")
    response.set_cookie(
        config.COOKIE,
        token,
        max_age=config.SESSION_SECONDS,
        secure=config.SECURE,
        httponly=True,
        samesite="strict",
        path="/",
    )
    return profile(user)


@router.post("/register", status_code=201)
def register(
    data: Register,
    request: Request,
    response: Response,
    db: Session = Depends(database),
):
    limits.throttle(
        "registration", 4, request.client.host if request.client else "", 12
    )
    if config.INVITE and not hmac.compare_digest(
        config.INVITE.encode(), data.code.encode()
    ):
        raise HTTPException(
            403, "Enter the registration code from your workspace owner."
        )
    name = data.full_name.strip()
    if not name or "\x00" in name or len(data.email) > 254:
        raise HTTPException(422, "Check your name and email.")
    if config.PORTFOLIO and not limits.increment(db, "signups", 30, limits.day()):
        raise HTTPException(
            429,
            "New accounts are paused until midnight UTC. You can still use the sample workspace.",
        )
    user = User(
        full_name=name,
        email=data.email.lower(),
        password_hash=password_hash(data.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            409, "That email is already registered. Try signing in."
        ) from None
    return start_session(user, response)


@router.post("/login")
def login(
    data: Login, request: Request, response: Response, db: Session = Depends(database)
):
    limits.throttle("login", 10, request.client.host if request.client else "", 30)
    limits.throttle("login_email", 5, data.email.lower(), 30)
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    salt = bytes.fromhex(user.password_hash.split(".")[0]) if user else None
    candidate = password_hash(data.password, salt)
    if not user or not hmac.compare_digest(user.password_hash, candidate):
        raise HTTPException(401, "Email or password is incorrect.")
    user.session_id = uid()
    db.commit()
    return start_session(user, response)


@router.get("/me")
def me(user=Depends(current_user)):
    return profile(user)


@router.post("/logout")
def logout(
    response: Response, user=Depends(current_user), db: Session = Depends(database)
):
    user.session_id = uid()
    db.commit()
    response.delete_cookie(config.COOKIE, path="/")
    return {"ok": True}
