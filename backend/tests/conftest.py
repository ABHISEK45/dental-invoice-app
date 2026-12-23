"""Tests run against the database in DATABASE_URL, migrated with `alembic upgrade head`.

Each test runs inside a transaction that is rolled back afterwards. Sign-in
tokens are made with a test key in place of a real Supabase project.
"""

import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import auth
from app.config import settings
from app.db import engine, get_db
from app.main import app

TEST_SUPABASE_URL = "https://test-project.supabase.co"
PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
settings.supabase_url = TEST_SUPABASE_URL
auth.signing_key = lambda token: PRIVATE_KEY.public_key()

# Stable Supabase user ids per email, as Supabase would give.
_ids: dict[str, str] = {}


def make_token(email: str, **overrides) -> str:
    key = overrides.pop("key", PRIVATE_KEY)
    claims = {
        "sub": _ids.setdefault(email, str(uuid.uuid4())),
        "email": email,
        "aud": "authenticated",
        "role": "authenticated",
        "iss": f"{TEST_SUPABASE_URL}/auth/v1",
        "iat": int(time.time()),
        "exp": int(time.time()) + 3600,
        **overrides,
    }
    return jwt.encode(claims, key, algorithm="ES256")


def headers_for(email: str) -> dict:
    return {"Authorization": f"Bearer {make_token(email)}"}


OWNER = "owner@example.com"


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()
    # Same settings as SessionLocal in app/db.py, so tests behave like the real app.
    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
        autoflush=False,
        expire_on_commit=False,
    )
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db):
    """Signed in as OWNER, who becomes the owner of every clinic a test creates."""
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app, headers=headers_for(OWNER))
    app.dependency_overrides.clear()


@pytest.fixture
def anonymous(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()
