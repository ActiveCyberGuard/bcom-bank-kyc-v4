import uuid
from datetime import timedelta

import jwt

from app.core.config import get_settings
from app.models.base import utcnow

ALGORITHM = "HS256"


def create_access_token(user_id: str, role: str) -> tuple[str, int]:
    s = get_settings()
    now = utcnow()
    exp = now + timedelta(minutes=s.access_token_minutes)
    claims = {
        "sub": user_id,
        "role": role,
        "jti": uuid.uuid4().hex,
        "iss": s.jwt_issuer,
        "iat": now,
        "exp": exp,
    }
    return jwt.encode(
        claims, s.secret_key, algorithm=ALGORITHM
    ), s.access_token_minutes * 60


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError on any problem. Algorithm is pinned (no 'alg: none')."""
    s = get_settings()
    return jwt.decode(
        token,
        s.secret_key,
        algorithms=[ALGORITHM],
        issuer=s.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "jti", "iss"]},
    )
