import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Role, User
from app.security import hash_password


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def override_db():
        db = test_sessions()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr("app.main.settings.upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr("app.main.SessionLocal", test_sessions)
    monkeypatch.setattr("app.notifications.SessionLocal", test_sessions)
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def register_citizen(client, email="citizen@example.com"):
    response = client.post(
        "/auth/register",
        json={
            "name": "Test Citizen",
            "email": email,
            "password": "SecurePass123",
            "phone": "+15551234567",
        },
    )
    assert response.status_code == 200
    return response.json()


def seed_admin(client):
    from app.database import get_db

    override = client.app.dependency_overrides[get_db]
    db = next(override())
    admin = User(
        name="Test Administrator",
        email="admin@example.com",
        password_hash=hash_password("SecurePass123"),
        role=Role.ADMIN,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    db.close()
    return admin
