import pytest
from app import documents
from app.test_database import temporary_database


@pytest.fixture(autouse=True)
def pg(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATA_DIR", tmp_path)
    with temporary_database():
        yield
