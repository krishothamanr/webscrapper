GOOD = {"x-access-code": "letmein", "x-origin-secret": "s3cret"}


def test_check_ok(make_client):
    c = make_client(access_code="letmein", origin_secret="s3cret")
    assert c.get("/api/check", headers=GOOD).status_code == 204


def test_check_wrong_code(make_client):
    c = make_client(access_code="letmein", origin_secret="s3cret")
    r = c.get("/api/check", headers={**GOOD, "x-access-code": "nope"})
    assert r.status_code == 401


def test_check_missing_origin_secret(make_client):
    c = make_client(access_code="letmein", origin_secret="s3cret")
    r = c.get("/api/check", headers={"x-access-code": "letmein"})
    assert r.status_code == 403


def test_check_no_origin_secret_configured(make_client):
    c = make_client(access_code="letmein", origin_secret=None)
    r = c.get("/api/check", headers={"x-access-code": "letmein"})
    assert r.status_code == 204


def test_check_locked_when_no_code_configured(make_client):
    c = make_client(access_code="", origin_secret=None)
    assert c.get("/api/check", headers={"x-access-code": ""}).status_code == 401


def test_health_needs_nothing(make_client):
    c = make_client(access_code="letmein", origin_secret="s3cret")
    assert c.get("/api/health").status_code == 200
