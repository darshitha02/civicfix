from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.config import settings


def test_migrations_create_all_feature_tables(tmp_path, monkeypatch):
    database_url = f"sqlite:///{(tmp_path / 'migration-test.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")

    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert {"users", "complaints", "image_attachments", "audit_logs"}.issubset(
            set(inspector.get_table_names())
        )
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        assert "phone" in user_columns
    finally:
        engine.dispose()
