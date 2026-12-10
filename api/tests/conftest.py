import os
from collections.abc import Generator
from pathlib import Path

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://ufir:ufir@localhost:5432/ufir_test",
)
database_name = TEST_DATABASE_URL.rsplit("/", 1)[-1].split("?")[0]
if database_name != "ufir_test":
    raise RuntimeError("Tests must use the ufir_test database")

os.environ["APP_ENV"] = "dev"
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["JWT_SECRET"] = "test-secret-not-the-dev-default-32b"
os.environ["LOGIN_RATE_LIMIT_PER_IP"] = "1000"
os.environ["LOGIN_RATE_LIMIT_PER_EMAIL"] = "1000"
os.environ["OCR_PROVIDER"] = "mock"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["MOCK_STEP_DELAY_SECONDS"] = "0"

import pytest
from alembic import command
from alembic.config import Config
from app.auth.rate_limit import login_rate_limiter
from app.config import get_settings
from app.database import SessionLocal
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def migrated() -> None:
    api_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> None:
    login_rate_limiter.reset()


@pytest.fixture
def db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.execute(text("DELETE FROM section_decisions"))
        session.execute(text("DELETE FROM section_suggestions"))
        session.execute(text("DELETE FROM statute_provisions"))
        session.execute(text("DELETE FROM statute_acts"))
        session.execute(text("DELETE FROM statute_corpora"))
        session.execute(text("DELETE FROM case_summary_flags"))
        session.execute(text("DELETE FROM case_drafts"))
        session.execute(text("DELETE FROM case_summaries"))
        session.execute(text("DELETE FROM resolution_decisions"))
        session.execute(text("DELETE FROM appearances"))
        session.execute(text("DELETE FROM persons"))
        session.execute(text("DELETE FROM field_corrections"))
        session.execute(text("DELETE FROM document_steps"))
        session.execute(text("DELETE FROM documents"))
        session.execute(text("DELETE FROM cases"))
        session.execute(text("DELETE FROM stations"))
        session.execute(text("DELETE FROM library_passages"))
        session.execute(text("DELETE FROM library_documents"))
        session.execute(text("DELETE FROM user_districts"))
        session.commit()
        session.close()


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client
