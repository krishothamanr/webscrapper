import httpx

from app import main
from app.photos import MAX_PHOTO, fetch_photo
from tests.conftest import sign_up

LI = "https://media.licdn.com/dms/image/v2/X/profile-displayphoto-scale_200_200/0/1?e=2147483647&v=beta&t=abc"
GH = "https://avatars.githubusercontent.com/u/1?v=4"
JPEG = b"\xff\xd8\xff\xe0fake-jpeg"


def http(status=200, kind="image/jpeg", body=JPEG, seen=None):
    def handler(req):
        if seen is not None:
            seen.append(str(req.url))
        return httpx.Response(status, headers={"content-type": kind}, content=body)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetches_linkedin_and_github_photos():
    assert fetch_photo(http(), LI) == (JPEG, "image/jpeg")
    assert fetch_photo(http(kind="image/png"), GH) == (JPEG, "image/png")


def test_refuses_other_hosts_without_fetching():
    seen = []
    for url in ["https://evil.example/x.jpg", "http://media.licdn.com/x", "https://media.licdn.com:8443/x",
                "https://user@media.licdn.com/x", "https://media.licdn.com.evil.example/x", "file:///etc/passwd", "http://169.254.169.254/"]:
        assert fetch_photo(http(seen=seen), url) is None, url
    assert seen == []


def test_refuses_redirects_non_images_and_big_files():
    assert fetch_photo(http(status=302), LI) is None
    assert fetch_photo(http(kind="text/html", body=b"<script>"), LI) is None
    assert fetch_photo(http(body=b"x" * (MAX_PHOTO + 1)), LI) is None


def test_photo_route_serves_image_to_logged_in_user(make_client):
    c = sign_up(make_client())
    main.app.dependency_overrides[main.get_photo_http] = lambda: http()
    r = c.get("/api/photo", params={"url": LI})
    assert r.status_code == 200 and r.content == JPEG
    assert r.headers["content-type"] == "image/jpeg" and "max-age=86400" in r.headers["cache-control"]
    assert c.get("/api/photo", params={"url": "https://evil.example/x.jpg"}).status_code == 404


def test_photo_route_requires_login(make_client):
    c = make_client()
    main.app.dependency_overrides[main.get_photo_http] = lambda: http()
    assert c.get("/api/photo", params={"url": LI}).status_code == 401
