import datetime as dt
import os
import time

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .database import get_db
from .models import User

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if len(SECRET_KEY) < 32:
    raise RuntimeError("Set SECRET_KEY to a unique value of at least 32 characters in .env")

failed_logins: dict[str, list[float]] = {}
signup_attempts: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())


def create_access_token(user: User) -> str:
    expires_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30)
    claims = {"sub": user.username, "uid": user.id, "role": user.role, "exp": expires_at}
    return jwt.encode(claims, SECRET_KEY, algorithm="HS256")


def get_current_user(request: Request, session: Session = Depends(get_db)) -> User:
    authorization = request.headers.get("authorization", "")
    try:
        claims = jwt.decode(authorization.removeprefix("Bearer "), SECRET_KEY, algorithms=["HS256"])
        user_id = claims.get("uid")
        if not isinstance(user_id, int):
            raise HTTPException(status_code=401, detail="Not signed in")
        user = session.get(User, user_id)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Not signed in") from None
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="Not signed in")
    session.info["workspace_id"] = user.workspace_id
    return user


def check_login_rate_limit(ip: str) -> None:
    now = time.time()
    recent = [attempt for attempt in failed_logins.get(ip, []) if now - attempt < 900]
    if len(recent) >= 5:
        failed_logins[ip] = recent
        raise HTTPException(status_code=429, detail="Too many attempts. Try again in 15 minutes.")
    failed_logins[ip] = recent


def record_failed_login(ip: str) -> None:
    failed_logins.setdefault(ip, []).append(time.time())


def check_signup_rate_limit(ip: str) -> None:
    now = time.time()
    recent = [attempt for attempt in signup_attempts.get(ip, []) if now - attempt < 3600]
    if len(recent) >= 5:
        signup_attempts[ip] = recent
        raise HTTPException(status_code=429, detail="Too many account creation attempts. Try again later.")
    recent.append(now)
    signup_attempts[ip] = recent
