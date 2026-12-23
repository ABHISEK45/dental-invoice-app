"""Sign-in with Supabase Auth.

The frontend signs people in with Supabase and sends the access token as
`Authorization: Bearer <token>`. We check its signature against the Supabase
project's public keys (JWKS), its issuer, audience and expiry. This needs the
project's asymmetric JWT signing keys (the default for new Supabase projects).
"""

from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

ALGORITHMS = ["ES256", "RS256"]
bearer = HTTPBearer(auto_error=False)


@dataclass
class Account:
    """The person signed in, as Supabase knows them."""

    id: str  # Supabase user id (the token's `sub`)
    email: str


def issuer() -> str:
    return f"{settings.supabase_url.rstrip('/')}/auth/v1"


@lru_cache
def jwks_client() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{issuer()}/.well-known/jwks.json", lifespan=3600, timeout=5)


def signing_key(token: str):
    """The public key for this token. Tests replace this."""
    return jwks_client().get_signing_key_from_jwt(token).key


def verify_token(token: str) -> Account:
    if not settings.supabase_url:
        raise HTTPException(503, "Sign-in isn't set up: SUPABASE_URL is missing")
    try:
        claims = jwt.decode(
            token,
            signing_key(token),
            algorithms=ALGORITHMS,
            audience="authenticated",
            issuer=issuer(),
            options={"require": ["exp", "sub", "iss", "aud"]},
        )
    except jwt.PyJWKClientConnectionError as error:
        # Supabase can't be reached. That isn't the person's fault, so don't sign them out.
        raise HTTPException(503, "Sign-in can't be checked right now. Try again in a minute") from error
    except (jwt.PyJWTError, ValueError) as error:
        raise HTTPException(401, "Please sign in again", headers={"WWW-Authenticate": "Bearer"}) from error
    email = (claims.get("email") or "").lower()
    if not email:
        raise HTTPException(401, "This account has no email address")
    return Account(id=claims["sub"], email=email)


def current_account(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Account:
    if credentials is None:
        raise HTTPException(401, "Please sign in", headers={"WWW-Authenticate": "Bearer"})
    return verify_token(credentials.credentials)
