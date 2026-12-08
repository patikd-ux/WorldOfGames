import pytest
from sqlalchemy.engine import URL

import Score


@pytest.fixture
def database_down(monkeypatch):
    # A database address where nothing listens (port 1): every connection is refused at once.
    # A real connection error, without needing MySQL for the unit tests.
    # Shared by all test files: pytest loads fixtures from conftest.py automatically.
    monkeypatch.setattr(Score, "_engine", None)
    monkeypatch.setattr(Score, "get_db_url", lambda: URL.create(
        "mysql+pymysql", username="test", password="test",
        host="127.0.0.1", port=1, database="games"))
