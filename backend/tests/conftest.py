import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app


@pytest.fixture
def make_client():
    def make(**settings):
        app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **settings)
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()
