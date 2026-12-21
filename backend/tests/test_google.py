import json

import httpx
import pytest

from app.sources.errors import SourceLimitError
from app.sources.exa import SearchHit
from app.sources.google import GoogleClient

ORGANIC = {"organic": [
    {"title": "Rithika Sri P - Chennai Institute of Technology", "link": "https://in.linkedin.com/in/rithika-sri-p-123", "snippet": "Education: Chennai Institute of Technology"},
    {"title": "No link"},
    {"title": "Portfolio", "link": "https://rithika.dev/"},
]}


def capture(status=200, body=ORGANIC):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(status, json=body)

    return GoogleClient(httpx.Client(transport=httpx.MockTransport(handler)), "k"), seen


def test_request_shape():
    google, seen = capture()
    google.search("Rithika Sri P Chennai Institute of Technology")
    req = seen[0]
    assert str(req.url) == "https://google.serper.dev/search" and req.method == "POST"
    assert req.headers["x-api-key"] == "k"
    assert json.loads(req.content)["q"] == "Rithika Sri P Chennai Institute of Technology"


def test_parses_organic_and_canonicalizes_linkedin():
    google, _ = capture()
    assert google.search("x") == [
        SearchHit("https://linkedin.com/in/rithika-sri-p-123", "Rithika Sri P - Chennai Institute of Technology", "Education: Chennai Institute of Technology"),
        SearchHit("https://rithika.dev/", "Portfolio", ""),
    ]


def test_429_raises_limit():
    google, _ = capture(429, {})
    with pytest.raises(SourceLimitError) as e:
        google.search("x")
    assert e.value.service == "Google"
