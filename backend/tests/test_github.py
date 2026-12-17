import json
from pathlib import Path

import httpx
import pytest

from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.github import GitHubClient, summarize, username_from_url

FIX = Path(__file__).parent / "fixtures"
USER = json.loads((FIX / "github_user.json").read_text())
REPOS = json.loads((FIX / "github_repos.json").read_text())


def client(handler, token=None):
    return GitHubClient(httpx.Client(transport=httpx.MockTransport(handler)), token)


def test_summarize_excludes_forks_and_ranks():
    stats, projects = summarize(USER, REPOS)
    assert [p.name for p in projects] == ["beta", "gamma", "alpha", "zeta", "eps", "delta"]
    assert stats.total_stars == 76
    assert stats.username == "ada"
    assert stats.followers == 42


def test_summarize_caps_projects_at_six():
    repos = [{**REPOS[0], "name": f"r{i}", "stargazers_count": i} for i in range(9)]
    assert len(summarize(USER, repos)[1]) == 6


def test_summarize_top_languages():
    assert summarize(USER, REPOS)[0].top_languages == ["Python", "TypeScript", "Go"]
    many = [{**REPOS[0], "language": lang} for lang in ["Go", "C", "Rust", "Zig", "Java", "Kotlin", "Go", None]]
    assert summarize(USER, many)[0].top_languages == ["Go", "C", "Java", "Kotlin", "Rust"]


def test_user_ok_and_repos():
    def handler(req):
        if req.url.path == "/users/ada":
            return httpx.Response(200, json=USER)
        assert req.url.params["type"] == "owner"
        return httpx.Response(200, json=REPOS)

    gh = client(handler)
    assert gh.user("ada")["login"] == "ada"
    assert len(gh.repos("ada")) == 8


def test_user_404_returns_none():
    assert client(lambda req: httpx.Response(404, json={})).user("ghost") is None


def test_profile_readme():
    def handler(req):
        assert req.url.path == "/repos/ada/ada/readme"
        return httpx.Response(200, text="# Hi https://kaggle.com/ada")

    assert "kaggle" in client(handler).profile_readme("ada")
    assert client(lambda req: httpx.Response(404)).profile_readme("ada") is None


def test_search_users_fetches_each_user():
    seen = []

    def handler(req):
        seen.append(req)
        if req.url.path == "/search/users":
            return httpx.Response(200, json={"items": [{"login": "ada"}]})
        return httpx.Response(200, json=USER)

    users = client(handler).search_users("Ada Lovelace")
    assert [u["login"] for u in users] == ["ada"]
    assert seen[0].url.params["q"] == "Ada Lovelace"


def test_rate_limit_raises():
    gh = client(lambda req: httpx.Response(403, headers={"x-ratelimit-remaining": "0"}))
    with pytest.raises(SourceLimitError) as e:
        gh.user("ada")
    assert e.value.service == "GitHub"


def test_server_error_and_network_error_unavailable():
    with pytest.raises(SourceUnavailable):
        client(lambda req: httpx.Response(502)).repos("ada")

    def boom(req):
        raise httpx.ConnectError("down")

    with pytest.raises(SourceUnavailable):
        client(boom).user("ada")


def test_token_header_sent():
    def handler(req):
        assert req.headers["authorization"] == "Bearer t"
        return httpx.Response(200, json=USER)

    client(handler, token="t").user("ada")


def test_username_from_url():
    assert username_from_url("https://github.com/ada/") == "ada"
    assert username_from_url("https://www.github.com/ada/some-repo") == "ada"
    assert username_from_url("github.com/ada-l") == "ada-l"
    assert username_from_url("https://gitlab.com/ada") is None
    assert username_from_url("https://github.com/") is None
    assert username_from_url("https://github.com/../admin") is None


def test_social_accounts_urls():
    def handler(req):
        assert req.url.path == "/users/ada/social_accounts"
        return httpx.Response(200, json=[{"provider": "linkedin", "url": "https://www.linkedin.com/in/ada"}, {"provider": "generic"}])
    assert client(handler).social_accounts("ada") == ["https://www.linkedin.com/in/ada"]


def test_social_accounts_missing_user():
    assert client(lambda req: httpx.Response(404)).social_accounts("ghost") == []


def test_logins_by_email_searches_users_and_commits():
    def handler(req):
        if req.url.path == "/search/users":
            assert req.url.params["q"] == "ada@x.dev in:email"
            return httpx.Response(200, json={"items": [{"login": "ada"}]})
        assert req.url.params["q"] == "author-email:ada@x.dev"
        return httpx.Response(200, json={"items": [{"author": {"login": "ada"}}, {"author": None}, {"author": {"login": "ada-work"}}]})
    assert client(handler).logins_by_email("ada@x.dev") == ["ada", "ada-work"]


def test_logins_by_email_rejected_query_is_unavailable():
    with pytest.raises(SourceUnavailable):
        client(lambda req: httpx.Response(422, json={"message": "Validation Failed"})).logins_by_email("x@y.z")
