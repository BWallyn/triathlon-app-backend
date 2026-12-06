import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["API_TOKEN"] = "test-token"
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        c.headers.update({"Authorization": "Bearer test-token"})
        yield c
