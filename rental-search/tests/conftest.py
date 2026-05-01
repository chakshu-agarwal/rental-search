import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from rental_screener.db import Base


@pytest.fixture
def db_session():
    """In-memory SQLite session for tests. Tables created fresh each test."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
