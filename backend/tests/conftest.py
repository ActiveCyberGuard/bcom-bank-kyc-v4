import os
import tempfile

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("SECRET_KEY", "test-only-secret-key-not-for-real-use-0123456789")
os.environ.setdefault("LOGIN_RATE_LIMIT_PER_MINUTE", "1000")
os.environ.setdefault(
    "FIELD_ENCRYPTION_KEY", "dGVzdC1vbmx5LWtleS0wMTIzNDU2Nzg5LWFiY2RlZmc="
)
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="bcom-test-uploads-"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Role, User  # noqa: E402
from app.security.passwords import hash_password  # noqa: E402
from app.security.ratelimit import login_limiter  # noqa: E402

PASSWORD = "Str0ng!Passw0rd#"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    login_limiter.reset()
    yield


@pytest.fixture(autouse=True)
def fake_ocr(monkeypatch):
    """Fast, deterministic OCR: the 'document' carries its own text after an OCRTEXT marker.
    A file without the marker is 'unreadable'. Real-engine tests re-enable the real function."""
    from app.services import ocr_service

    def fake(data, content_type):
        marker = b"\nOCRTEXT:"
        return data.split(marker, 1)[1].decode() if marker in data else ""

    monkeypatch.setattr(ocr_service, "extract_text", fake)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


def make_user(db, username, role: Role, active=True) -> User:
    u = User(
        username=username,
        email=f"{username}@demo.example.com",
        full_name=username.title(),
        role=role.value,
        password_hash=hash_password(PASSWORD),
        is_active=active,
    )
    db.add(u)
    db.commit()
    return u


@pytest.fixture
def users(db):
    return {r.value: make_user(db, f"{r.value}1", r) for r in Role}


def login(client, username, password=PASSWORD):
    return client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )


@pytest.fixture
def auth(client, users):
    """auth('admin') -> Authorization header for that demo role."""

    def _auth(role: str) -> dict:
        token = login(client, f"{role}1").json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _auth
