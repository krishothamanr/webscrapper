import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.config import Settings, get_settings
from app.db import get_db, now
from app.mail import Mailer, get_mailer

DOMAIN = "hclguvi.com"
COOKIE = "session"
SESSION_DAYS = 7
CHECK_EMAIL = {"detail": "Check your email for a link."}
LOCAL_PART = re.compile(r"[a-z0-9._%+-]+")
SAFE = {"GET", "HEAD", "OPTIONS"}

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash("never-a-real-password")

SettingsDep = Annotated[Settings, Depends(get_settings)]
DB = Annotated[Database, Depends(get_db)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]


def _same(given: str | None, expected: str) -> bool:
    return hmac.compare_digest((given or "").encode(), expected.encode())


def guard(request: Request, settings: SettingsDep) -> None:
    if settings.origin_secret and not _same(request.headers.get("x-origin-secret"), settings.origin_secret):
        raise HTTPException(403, "Forbidden")
    if request.method in SAFE:
        return
    origin = request.headers.get("origin")
    if request.headers.get("x-requested-with") != "profile-scout" or (origin and origin != settings.app_url.rstrip("/")):
        raise HTTPException(403, "Forbidden")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request, db: DB) -> dict:
    token = request.cookies.get(COOKIE)
    session = token and db.sessions.find_one({"token_hash": _digest(token), "expires_at": {"$gt": now()}})
    user = session and db.users.find_one({"_id": session["user_id"]})
    if not user:
        raise HTTPException(401, "Log in first")
    return user


User = Annotated[dict, Depends(current_user)]
router = APIRouter(prefix="/api/auth", dependencies=[Depends(guard)])


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class EmailOnly(BaseModel):
    email: str = Field(max_length=254)


class Token(BaseModel):
    token: str = Field(max_length=100)


class NewPassword(Token):
    password: str = Field(min_length=10, max_length=128)


def _normal(email: str) -> str:
    return email.strip().lower()


def company_email(email: str) -> str | None:
    local, at, domain = _normal(email).partition("@")
    return f"{local}@{domain}" if at and domain == DOMAIN and LOCAL_PART.fullmatch(local) else None


def _password_ok(hash_: str, password: str) -> bool:
    try:
        return hasher.verify(hash_, password)
    except (VerificationError, InvalidHashError):
        return False


def _start_session(db: Database, response: Response, settings: Settings, user_id) -> None:
    token = secrets.token_urlsafe(32)
    db.sessions.insert_one({"token_hash": _digest(token), "user_id": user_id, "expires_at": now() + timedelta(days=SESSION_DAYS)})
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, secure=settings.cookie_secure, samesite="strict", path="/")


def _send_link(db: Database, mailer: Mailer, user: dict, kind: str, valid: timedelta, subject: str, body: str) -> None:
    if not _mail_allowed(db, user["email"]):
        return
    db.tokens.delete_many({"user_id": user["_id"], "kind": kind})
    token = secrets.token_urlsafe(32)
    db.tokens.insert_one({"token_hash": _digest(token), "user_id": user["_id"], "kind": kind, "expires_at": now() + valid})
    mailer.send(user["email"], subject, body.replace("{token}", token))


def _use_link(db: Database, token: str, kind: str):
    doc = db.tokens.find_one_and_delete({"token_hash": _digest(token), "kind": kind})
    if not doc or doc["expires_at"] <= now():
        raise HTTPException(400, "This link is invalid or has expired.")
    return doc["user_id"]


def _recent(db: Database, key: str, minutes: int) -> int:
    return db.attempts.count_documents({"key": key, "at": {"$gt": now() - timedelta(minutes=minutes)}})


def _note(db: Database, key: str) -> None:
    db.attempts.insert_one({"key": key, "at": now()})


def _mail_allowed(db: Database, to: str) -> bool:
    key = f"mail:{to}"
    if _recent(db, key, 60) >= 3:
        return False
    _note(db, key)
    return True


def _client_ip(request: Request, settings: Settings) -> str:
    if settings.origin_secret and (ip := request.headers.get("x-real-ip")):
        return ip
    return request.client.host if request.client else "unknown"


@router.post("/register", status_code=202)
def register(body: EmailOnly, db: DB, mailer: MailerDep, settings: SettingsDep):
    if not (email := company_email(body.email)):
        raise HTTPException(422, f"Use your @{DOMAIN} email.")
    try:
        db.users.insert_one({"email": email, "password_hash": None, "verified": False, "created_at": now()})
    except DuplicateKeyError:
        pass
    user = db.users.find_one({"email": email})
    if user["verified"]:
        if _mail_allowed(db, email):
            mailer.send(email, "You already have a Profile Scout account",
                        f"Someone tried to sign up with this email. If it was you, log in or use Forgot password at {settings.app_url}")
        return CHECK_EMAIL
    _send_link(db, mailer, user, "verify", timedelta(hours=24), "Finish setting up Profile Scout",
               f"Open this link to confirm your email and choose your password. It works once and expires in 24 hours.\n\n{settings.app_url}/verify?token={{token}}")
    return CHECK_EMAIL


def _set_password(db: Database, response: Response, settings: Settings, user_id, password: str) -> dict:
    db.users.update_one({"_id": user_id}, {"$set": {"password_hash": hasher.hash(password), "verified": True}})
    db.sessions.delete_many({"user_id": user_id})
    db.tokens.delete_many({"user_id": user_id})
    _start_session(db, response, settings, user_id)
    return {"email": db.users.find_one({"_id": user_id})["email"]}


@router.post("/verify")
def verify(body: NewPassword, response: Response, db: DB, settings: SettingsDep):
    return _set_password(db, response, settings, _use_link(db, body.token, "verify"), body.password)


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: DB, settings: SettingsDep):
    email = _normal(body.email)
    by_email, by_ip = f"login:{email}", f"ip:{_client_ip(request, settings)}"
    if _recent(db, by_email, 15) >= 5 or _recent(db, by_ip, 15) >= 50:
        raise HTTPException(429, "Too many tries. Wait 15 minutes and try again.")
    user = db.users.find_one({"email": email})
    if not _password_ok((user or {}).get("password_hash") or DUMMY_HASH, body.password) or not (user and user["verified"]):
        _note(db, by_email)
        _note(db, by_ip)
        raise HTTPException(401, "Wrong email or password.")
    if hasher.check_needs_rehash(user["password_hash"]):
        db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hasher.hash(body.password)}})
    _start_session(db, response, settings, user["_id"])
    return {"email": email}


@router.post("/logout", status_code=204)
def logout(request: Request, db: DB, settings: SettingsDep):
    if token := request.cookies.get(COOKIE):
        db.sessions.delete_one({"token_hash": _digest(token)})
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=settings.cookie_secure, samesite="strict")
    return response


@router.post("/forgot", status_code=202)
def forgot(body: EmailOnly, db: DB, mailer: MailerDep, settings: SettingsDep):
    user = db.users.find_one({"email": _normal(body.email), "verified": True})
    if user:
        _send_link(db, mailer, user, "reset", timedelta(minutes=30), "Reset your Profile Scout password",
                   f"Open this link to set a new password. It works once and expires in 30 minutes.\n\n{settings.app_url}/reset?token={{token}}\n\nIf you didn't ask for this, ignore this email.")
    return CHECK_EMAIL


@router.post("/reset")
def reset(body: NewPassword, response: Response, db: DB, settings: SettingsDep):
    return _set_password(db, response, settings, _use_link(db, body.token, "reset"), body.password)


@router.get("/me")
def me(user: User):
    return {"email": user["email"]}
