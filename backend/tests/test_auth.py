import pytest

from app.auth import company_email
from app.db import now
from tests.conftest import PASSWORD, sign_up

ADA = {"email": "ada@hclguvi.com", "password": PASSWORD}
REG = {"email": "ada@hclguvi.com"}


@pytest.fixture
def client(make_client):
    return make_client()


def test_health_needs_nothing(make_client):
    assert make_client(origin_secret="s3cret").get("/api/health").status_code == 200


@pytest.mark.parametrize("email", ["ada@gmail.com", "x@hclguvi.com.evil.com", "a@b@hclguvi.com", "@hclguvi.com", "ada@sub.hclguvi.com", "a d@hclguvi.com"])
def test_only_company_emails(email):
    assert company_email(email) is None


def test_company_email_is_normalised():
    assert company_email("  Ada@HCLGUVI.com ") == "ada@hclguvi.com"


def test_register_rejects_other_domains(client):
    r = client.post("/api/auth/register", json={"email": "ada@gmail.com", "password": PASSWORD})
    assert r.status_code == 422 and "hclguvi.com" in r.json()["detail"]
    assert client.get("/api/auth/me").status_code == 401


def test_register_rejects_short_password(client):
    assert client.post("/api/auth/register", json={**ADA, "password": "short"}).status_code == 422


def test_sign_up_logs_in(client):
    sign_up(client)
    assert client.get("/api/auth/me").json() == {"email": "ada@hclguvi.com"}


def test_tokens_and_passwords_stored_hashed(client, mailer, db):
    sign_up(client)
    assert PASSWORD not in str(db.users.find_one())
    client.post("/api/auth/forgot", json=REG)
    assert mailer.token() not in str(list(db.tokens.find()))


def test_login_and_logout(make_client, mailer):
    sign_up(make_client())
    c = make_client()
    assert c.get("/api/auth/me").status_code == 401
    r = c.post("/api/auth/login", json={"email": "ADA@hclguvi.com ", "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert c.get("/api/auth/me").status_code == 200
    assert c.post("/api/auth/logout").status_code == 204
    assert c.get("/api/auth/me").status_code == 401


def test_secure_cookie_when_configured(make_client, mailer):
    r = make_client(cookie_secure=True).post("/api/auth/register", json=ADA)
    assert "secure" in r.headers["set-cookie"].lower()


def test_wrong_password_and_unknown_email_look_the_same(make_client, mailer):
    sign_up(make_client())
    c = make_client()
    wrong = c.post("/api/auth/login", json={"email": "ada@hclguvi.com", "password": "nope nope nope"})
    unknown = c.post("/api/auth/login", json={"email": "bob@hclguvi.com", "password": "nope nope nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_register_existing_account_is_refused_and_keeps_password(make_client):
    sign_up(make_client())
    c = make_client()
    r = c.post("/api/auth/register", json={**ADA, "password": "hijacker password"})
    assert r.status_code == 409
    assert c.post("/api/auth/login", json=ADA).status_code == 200


def test_unfinished_old_sign_up_can_be_completed(client, db):
    db.users.insert_one({"email": "ada@hclguvi.com", "password_hash": None, "verified": False, "created_at": now()})
    sign_up(client)
    assert client.get("/api/auth/me").status_code == 200


def test_five_failures_lock_the_email(make_client, mailer):
    sign_up(make_client())
    c = make_client()
    for _ in range(5):
        c.post("/api/auth/login", json={"email": "ada@hclguvi.com", "password": "wrong password"})
    assert c.post("/api/auth/login", json=ADA).status_code == 429


def test_successful_logins_do_not_count_against_shared_wifi(make_client, mailer):
    sign_up(make_client())
    c = make_client()
    for _ in range(60):
        assert c.post("/api/auth/login", json=ADA).status_code == 200


def test_many_failures_from_one_ip_are_limited(make_client, mailer):
    sign_up(make_client())
    c = make_client()
    for i in range(50):
        c.post("/api/auth/login", json={"email": f"user{i}@hclguvi.com", "password": "Hclguvi@123"})
    assert c.post("/api/auth/login", json=ADA).status_code == 429


def test_emails_capped_per_address(client, mailer):
    sign_up(client)
    for _ in range(5):
        client.post("/api/auth/forgot", json=REG)
    assert len(mailer.sent) == 3


def test_requests_over_the_email_cap_keep_the_last_link_working(client, mailer):
    sign_up(client)
    for _ in range(3):
        client.post("/api/auth/forgot", json=REG)
    last = mailer.token()
    for _ in range(5):
        client.post("/api/auth/forgot", json=REG)
    assert client.post("/api/auth/reset", json={"token": last, "password": PASSWORD}).status_code == 200


def test_forgot_unknown_email_looks_the_same(client, mailer):
    r = client.post("/api/auth/forgot", json={"email": "nobody@hclguvi.com"})
    assert r.status_code == 202 and r.json() == {"detail": "Check your email for a link."}
    assert not mailer.sent


def test_reset_password_ends_old_sessions(make_client, mailer):
    old = sign_up(make_client())
    other = make_client()
    other.post("/api/auth/forgot", json={"email": "ada@hclguvi.com"})
    r = other.post("/api/auth/reset", json={"token": mailer.token(), "password": "brand new password"})
    assert r.status_code == 200
    assert other.get("/api/auth/me").status_code == 200
    assert old.get("/api/auth/me").status_code == 401
    assert other.post("/api/auth/login", json={"email": "ada@hclguvi.com", "password": "brand new password"}).status_code == 200


def test_links_use_app_url_not_host(make_client, mailer):
    c = sign_up(make_client(app_url="https://scout.example"))
    c.post("/api/auth/forgot", json=REG, headers={"host": "evil.example", "origin": "https://scout.example"})
    assert "https://scout.example/reset?token=" in mailer.sent[0]["body"]


def test_post_without_csrf_header_rejected(client):
    r = client.post("/api/auth/register", json=ADA, headers={"x-requested-with": ""})
    assert r.status_code == 403


def test_post_from_other_origin_rejected(client):
    r = client.post("/api/auth/register", json=ADA, headers={"origin": "https://evil.example"})
    assert r.status_code == 403


def test_origin_secret_required_when_set(make_client):
    c = make_client(origin_secret="s3cret")
    assert c.get("/api/auth/me").status_code == 403
    assert c.get("/api/auth/me", headers={"x-origin-secret": "s3cret"}).status_code == 401



def test_mail_never_logs_links_on_the_live_site(caplog):
    from app.mail import Mailer
    Mailer("", "", local=False).send("ada@hclguvi.com", "Reset", "https://x/reset?token=SECRET")
    Mailer("", "", local=True).send("ada@hclguvi.com", "Reset", "https://x/reset?token=LOCAL")
    assert "SECRET" not in caplog.text and "LOCAL" in caplog.text
