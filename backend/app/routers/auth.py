import logging
from datetime import timedelta
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session
from ..config import ACCESS_MINUTES, COOKIE_DOMAIN, PROD, REFRESH_DAYS
from ..db import get_db
from ..deps import current_user
from ..models import LoginAttempt, User, now
from ..security import DUMMY_HASH, hash_password, keyed_hash, make_token, read_token, verify_password

router = APIRouter()
log = logging.getLogger("sellzy.auth")
COOKIE = "sellzy_refresh"
COOKIE_PATH = "/api/token"  # the browser sends the refresh cookie only to /api/token/*
WINDOW, MAX_PER_EMAIL, MAX_PER_IP = timedelta(minutes=15), 5, 30

def set_refresh_cookie(resp: Response, user: User):
    resp.set_cookie(COOKIE, make_token(user.id, "refresh", user.token_version), max_age=REFRESH_DAYS * 86400, httponly=True,
                    secure=PROD, samesite="strict", path=COOKIE_PATH, domain=COOKIE_DOMAIN)

def access_payload(user: User):
    return {"access": make_token(user.id, "access", user.token_version), "token_type": "bearer", "expires_in": ACCESS_MINUTES * 60}

def client_ip(request: Request) -> str: return request.client.host if request.client else "unknown"

def locked(db: Session, eh: str, ih: str) -> bool:
    since = now() - WINDOW
    by_email = db.scalar(select(func.count(LoginAttempt.id)).where(LoginAttempt.email_hash == eh, LoginAttempt.created_at > since)) or 0
    by_ip = db.scalar(select(func.count(LoginAttempt.id)).where(LoginAttempt.ip_hash == ih, LoginAttempt.created_at > since)) or 0
    return by_email >= MAX_PER_EMAIL or by_ip >= MAX_PER_IP

def record_failure(db: Session, eh: str, ih: str):
    db.add(LoginAttempt(email_hash=eh, ip_hash=ih))
    db.execute(delete(LoginAttempt).where(LoginAttempt.created_at < now() - timedelta(days=1)))
    db.commit()

class Login(BaseModel):
    username: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    password: str = Field(max_length=128)

@router.post("/token")
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    ident = (body.email or body.username or "").strip().lower()
    eh, ih = keyed_hash("email", ident), keyed_hash("ip", client_ip(request))
    if locked(db, eh, ih):
        log.warning("login blocked (too many failures) ip=%s", client_ip(request))
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.", headers={"Retry-After": str(int(WINDOW.total_seconds()))})
    user = db.scalar(select(User).where(User.email == ident))
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not (user and ok and user.active):
        record_failure(db, eh, ih)
        log.warning("failed login ip=%s account=%s", client_ip(request), eh[:8])
        raise HTTPException(401, "Incorrect email or password")
    db.execute(delete(LoginAttempt).where(LoginAttempt.email_hash == eh))
    user.last_login = now(); db.commit()
    set_refresh_cookie(response, user)
    return access_payload(user)

@router.post("/token/refresh")
def refresh(response: Response, db: Session = Depends(get_db), sellzy_refresh: str | None = Cookie(default=None)):
    claims = read_token(sellzy_refresh, "refresh") if sellzy_refresh else None
    user = db.get(User, claims[0]) if claims else None
    if not user or not user.active or user.token_version != claims[1]:
        raise HTTPException(401, "Session expired")
    set_refresh_cookie(response, user)  # sliding session: each refresh issues a fresh cookie
    return access_payload(user)

@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE, path=COOKIE_PATH, domain=COOKIE_DOMAIN)

@router.get("/users/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}

class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

@router.post("/users/me/password")
def change_password(body: PasswordChange, request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    eh, ih = keyed_hash("email", user.email), keyed_hash("ip", client_ip(request))
    if locked(db, eh, ih):  # a stolen access token must not be able to guess the current password
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.", headers={"Retry-After": str(int(WINDOW.total_seconds()))})
    if not verify_password(body.current_password, user.password_hash):
        record_failure(db, eh, ih)
        raise HTTPException(400, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(422, "Choose a password different from the current one")
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1  # signs out every other session and invalidates all previously issued tokens
    db.commit()
    set_refresh_cookie(response, user)
    return access_payload(user)
