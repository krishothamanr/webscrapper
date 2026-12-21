import httpx

from app.models import safe_photo

MAX_PHOTO = 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


def fetch_photo(http: httpx.Client, url: str) -> tuple[bytes, str] | None:
    """Download a profile photo from LinkedIn's or GitHub's image host, so the browser loads it from our own site
    (blockers stop licdn.com on other sites). Anything other than a small image from those hosts gives None."""
    if safe_photo(url) != url:
        return None
    try:
        with http.stream("GET", url, follow_redirects=False, timeout=10) as r:
            kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
            if r.status_code != 200 or kind not in IMAGE_TYPES:
                return None
            body = bytearray()
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_PHOTO:
                    return None
            return bytes(body), kind
    except httpx.HTTPError:
        return None
