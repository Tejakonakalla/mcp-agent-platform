"""Password hashing and OAuth2 bearer JWTs."""
from __future__ import annotations

import time
from dataclasses import dataclass

import bcrypt
import jwt

ALGO = "HS256"
ISSUER = "mcp-agent-platform"


@dataclass(frozen=True)
class Principal:
    username: str
    role: str


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def create_token(secret: str, p: Principal, ttl_minutes: int) -> str:
    now = int(time.time())
    return jwt.encode({"sub": p.username, "role": p.role, "scope": p.role, "iss": ISSUER,
                       "iat": now, "exp": now + ttl_minutes * 60}, secret, algorithm=ALGO)


def decode_token(secret: str, token: str) -> Principal:
    """Raises jwt.PyJWTError on any problem (expired, bad signature, wrong issuer...)."""
    data = jwt.decode(token, secret, algorithms=[ALGO], issuer=ISSUER, options={"require": ["exp", "sub", "iss"]})
    return Principal(username=data["sub"], role=data["role"])
