import json

import httpx
import pytest

from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import ExaClient, SearchHit

RESULTS = {"results": [{"url": "https://linkedin.com/in/ada", "title": "Ada Lovelace - Infosys", "text": "Engineer"}, {"url": "https://x.dev"}]}


def capture(status=200, body=RESULTS):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(status, json=body)

    return ExaClient(httpx.Client(transport=httpx.MockTransport(handler)), "k"), seen


def test_people_request_shape():
    exa, seen = capture()
    exa.people("Ada Lovelace Infosys")
    req = seen[0]
    assert str(req.url) == "https://api.exa.ai/search"
    assert req.method == "POST"
    assert req.headers["x-api-key"] == "k"
    assert json.loads(req.content) == {"query": "Ada Lovelace Infosys", "category": "people", "numResults": 10, "contents": {"text": {"maxCharacters": 1500}}}


def test_on_domains_request_shape():
    exa, seen = capture()
    exa.on_domains("Ada", ["leetcode.com", "kaggle.com"], 5)
    assert json.loads(seen[0].content) == {"query": "Ada", "includeDomains": ["leetcode.com", "kaggle.com"], "numResults": 5, "contents": {"text": {"maxCharacters": 1500}}}


def test_parses_results():
    exa, _ = capture()
    assert exa.people("Ada") == [SearchHit("https://linkedin.com/in/ada", "Ada Lovelace - Infosys", "Engineer"), SearchHit("https://x.dev", "", "")]


def test_429_raises_limit():
    exa, _ = capture(429, {})
    with pytest.raises(SourceLimitError) as e:
        exa.people("Ada")
    assert e.value.service == "Exa"


def test_bad_key_unavailable():
    exa, _ = capture(401, {})
    with pytest.raises(SourceUnavailable):
        exa.on_domains("Ada", ["kaggle.com"])
