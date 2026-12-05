from datetime import datetime, timedelta, timezone
from functools import lru_cache

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import UserProfile

bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, encoded: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), encoded.encode())
    except (ValueError, TypeError):
        return False


def issue_local_token(user: UserProfile) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user.id,
            "email": user.email,
            "organization_id": user.organization_id,
            "role": user.role,
            "iat": now,
            "exp": now + timedelta(hours=8),
            "iss": "smart-roster-local",
        },
        settings.local_auth_secret,
        algorithm="HS256",
    )


@lru_cache(maxsize=1)
def _jwks_client() -> PyJWKClient:
    if not settings.supabase_url:
        raise HTTPException(503, "Supabase Auth is not configured")
    return PyJWKClient(f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json")


def decode_token(token: str) -> dict:
    try:
        if settings.auth_mode == "local":
            return jwt.decode(token, settings.local_auth_secret, algorithms=["HS256"], issuer="smart-roster-local")
        if settings.supabase_jwt_secret:
            issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None
            return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], issuer=issuer, options={"verify_aud": False})
        key = _jwks_client().get_signing_key_from_jwt(token).key
        issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None
        return jwt.decode(token, key, algorithms=["ES256", "RS256", "EdDSA"], issuer=issuer, options={"verify_aud": False})
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "Your session is invalid or has expired") from exc


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> UserProfile:
    if not credentials:
        raise HTTPException(401, "Sign in to continue")
    claims = decode_token(credentials.credentials)
    user = db.get(UserProfile, claims.get("sub"))
    if not user or not user.active:
        raise HTTPException(401, "Account is inactive or no longer available")
    return user


def require_roles(*roles: str):
    def check(user: UserProfile = Depends(current_user)) -> UserProfile:
        if user.role not in roles:
            raise HTTPException(403, "Your role cannot perform this action")
        return user

    return check
