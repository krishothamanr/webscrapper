import httpx

from app.links import linkedin_slug
from app.sources.errors import send
from app.sources.exa import SearchHit

URL = "https://google.serper.dev/search"


def _canonical(url: str) -> str:
    slug = linkedin_slug(url)
    return f"https://linkedin.com/in/{slug}" if slug else url


class GoogleClient:
    """Google web results through Serper's API (not scraping Google)."""

    def __init__(self, http: httpx.Client, api_key: str):
        self.http = http
        self.api_key = api_key

    def search(self, query: str) -> list[SearchHit]:
        r = send("Google", self.http, "POST", URL, json={"q": query, "gl": "in", "num": 10}, headers={"X-API-KEY": self.api_key})
        return [
            SearchHit(_canonical(h["link"]), h.get("title") or "", h.get("snippet") or "")
            for h in r.json().get("organic", []) if h.get("link")
        ]
