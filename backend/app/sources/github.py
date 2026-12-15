import re
from collections import Counter

import httpx

from app.links import host_of, normalize_url
from app.models import GitHubStats, Project
from app.sources.errors import SourceUnavailable, send

API = "https://api.github.com"


def username_from_url(url: str) -> str | None:
    if host_of(url) != "github.com":
        return None
    first = normalize_url(url).split("/")[3:4]
    return first[0] if first and re.fullmatch(r"[A-Za-z0-9-]{1,39}", first[0]) else None


class GitHubClient:
    def __init__(self, http: httpx.Client, token: str | None = None):
        self.http = http
        self.headers = {"Accept": "application/vnd.github+json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def _get(self, path: str, headers: dict | None = None, **params) -> httpx.Response:
        return send("GitHub", self.http, "GET", API + path, params=params, headers={**self.headers, **(headers or {})})

    def _json(self, path: str, **params):
        r = self._get(path, **params)
        if r.status_code == 404:
            raise SourceUnavailable("GitHub", f"{path} not found")
        return r.json()

    def user(self, username: str) -> dict | None:
        r = self._get(f"/users/{username}")
        return None if r.status_code == 404 else r.json()

    def repos(self, username: str) -> list[dict]:
        return self._json(f"/users/{username}/repos", per_page=100, type="owner", sort="pushed")

    def profile_readme(self, username: str) -> str | None:
        r = self._get(f"/repos/{username}/{username}/readme", headers={"Accept": "application/vnd.github.raw+json"})
        return None if r.status_code == 404 else r.text

    def search_users(self, name: str, city: str | None, limit: int = 5) -> list[dict]:
        q = f"{name} in:name" + (f' location:"{city}"' if city else "")
        items = self._json("/search/users", q=q, per_page=limit)["items"]
        return [u for u in (self.user(i["login"]) for i in items[:limit]) if u]


def summarize(user: dict, repos: list[dict]) -> tuple[GitHubStats, list[Project]]:
    own = [r for r in repos if not r.get("fork")]
    ranked = sorted(own, key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at") or ""), reverse=True)
    langs = Counter(r["language"] for r in own if r.get("language"))
    stats = GitHubStats(
        username=user["login"],
        url=user["html_url"],
        public_repos=user.get("public_repos", 0),
        followers=user.get("followers", 0),
        total_stars=sum(r.get("stargazers_count", 0) for r in own),
        top_languages=[lang for lang, _ in sorted(langs.items(), key=lambda kv: (-kv[1], kv[0]))[:5]],
    )
    projects = [
        Project(
            name=r["name"],
            description=r.get("description"),
            languages=[r["language"]] if r.get("language") else [],
            stars=r.get("stargazers_count", 0),
            url=r["html_url"],
            updated_at=r.get("pushed_at") or "",
        )
        for r in ranked[:6]
    ]
    return stats, projects
