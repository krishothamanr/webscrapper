import re

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.db import ensure_indexes, get_db
from app.mail import get_mailer
from app.main import app

PASSWORD = "correct horse battery"
CSRF = {"x-requested-with": "profile-scout"}


class FakeMailer:
    def __init__(self):
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append({"to": to, "subject": subject, "body": body})

    def token(self):
        return re.search(r"token=(\S+)", self.sent[-1]["body"]).group(1)


@pytest.fixture
def db():
    d = mongomock.MongoClient().db
    ensure_indexes(d)
    return d


@pytest.fixture
def mailer():
    return FakeMailer()


@pytest.fixture
def make_client(db, mailer):
    def make(**settings):
        settings = {"cookie_secure": False, "app_url": "http://testserver", **settings}
        app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, **settings)
        app.dependency_overrides[get_db] = lambda: db
        app.dependency_overrides[get_mailer] = lambda: mailer
        return TestClient(app, headers=CSRF)

    yield make
    app.dependency_overrides.clear()


def sign_up(client, mailer, email="ada@hclguvi.com", password=PASSWORD):
    assert client.post("/api/auth/register", json={"email": email}).status_code == 202
    r = client.post("/api/auth/verify", json={"token": mailer.token(), "password": password})
    assert r.status_code == 200
    return client
