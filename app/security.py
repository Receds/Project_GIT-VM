"""Auth: password hashing (stdlib pbkdf2) + session/role helpers.

No bcrypt on purpose — pbkdf2_hmac is stdlib and installs painlessly on Windows.
"""
import hashlib
import hmac
import os
from typing import Optional

from fastapi import Request, HTTPException, status

from . import db

_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITERATIONS)
    return f"pbkdf2${_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iters, salt_hex, hash_hex = stored.split("$")
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(iters)
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except Exception:
        return False


# --- Session helpers -----------------------------------------------------

def login_user(request: Request, user_id: int) -> None:
    request.session["user_id"] = user_id


def logout_user(request: Request) -> None:
    request.session.clear()


def current_user(request: Request):
    """Return the logged-in user row, or None."""
    uid = request.session.get("user_id")
    if uid is None:
        return None
    return db.get_user(uid)


# --- Guards (call inside routes) -----------------------------------------

def require_login(request: Request):
    user = current_user(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/login"},
        )
    return user


def require_roles(request: Request, *roles: str):
    user = require_login(request)
    if user["role"] not in roles:
        raise HTTPException(status_code=403, detail="You don't have access to that area.")
    return user
