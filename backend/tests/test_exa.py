import json

import httpx
import pytest

from app.sources.errors import SourceLimitError, SourceUnavailable
from app.models import Education, Experience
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
    body = json.loads(req.content)
    assert body["query"] == "Ada Lovelace Infosys"
    assert body["category"] == "people"
    assert body["contents"] == {"text": {"maxCharacters": 1500}}
    assert "LinkedIn" in body["objective"]
    assert "numResults" not in body


def test_on_domains_request_shape():
    exa, seen = capture()
    exa.on_domains("Ada", ["leetcode.com", "kaggle.com"])
    body = json.loads(seen[0].content)
    assert body["includeDomains"] == ["leetcode.com", "kaggle.com"]
    assert body["contents"] == {"text": {"maxCharacters": 1500}}
    assert "profile" in body["objective"]
    assert "numResults" not in body and "category" not in body


def test_parses_results():
    exa, _ = capture()
    assert exa.people("Ada") == [SearchHit("https://linkedin.com/in/ada", "Ada Lovelace - Infosys", "Engineer"), SearchHit("https://x.dev", "", "")]


PHOTO = "https://media.licdn.com/dms/image/v2/X/profile-displayphoto-scale_200_200/0/1?e=2147483647&v=beta&t=abc"
ROSHINI = {"results": [{"url": "https://linkedin.com/in/roshini-m", "title": "Roshini M", "text": "Big Data Engineer", "image": PHOTO, "entities": [{"type": "person", "properties": {
    "workHistory": [{"title": "Big Data Engineer", "dates": {"from": "2023-08-01", "to": None}, "company": {"name": "Saturam"}}, {"title": "No company"}],
    "educationHistory": [{"degree": "Bachelor of Engineering - BE, Computer Science", "dates": {"from": "2019", "to": "2023"},
                          "institution": {"name": "Government College of Engineering, Salem"}}, {"degree": "No school"}],
}}]}]}


def test_parses_linkedin_history_from_entities():
    exa, _ = capture(body=ROSHINI)
    hit = exa.people("Roshini M")[0]
    src = "https://linkedin.com/in/roshini-m"
    assert hit.experience == [Experience(title="Big Data Engineer", company="Saturam", start="Aug 2023", end="Present", source_url=src)]
    assert hit.education == [Education(school="Government College of Engineering, Salem", degree="Bachelor of Engineering - BE, Computer Science",
                                       start="2019", end="2023", source_url=src)]
    assert hit.photo == PHOTO


def test_default_linkedin_avatar_is_no_photo():
    body = {"results": [{"url": "https://linkedin.com/in/x", "image": "https://static.licdn.com/aero-v1/sc/h/9c8pery4andzj6ohjkjp54ma2"}]}
    exa, _ = capture(body=body)
    assert exa.people("x")[0].photo is None


def test_429_raises_limit():
    exa, _ = capture(429, {})
    with pytest.raises(SourceLimitError) as e:
        exa.people("Ada")
    assert e.value.service == "Exa"


def test_bad_key_unavailable():
    exa, _ = capture(401, {})
    with pytest.raises(SourceUnavailable):
        exa.on_domains("Ada", ["kaggle.com"])


def test_contents_request_shape_and_parse():
    exa, seen = capture(body=ROSHINI | {"statuses": [{"id": "https://linkedin.com/in/roshini-m", "status": "success"}]})
    hit = exa.contents("https://linkedin.com/in/roshini-m")
    assert str(seen[0].url) == "https://api.exa.ai/contents"
    assert json.loads(seen[0].content) == {"urls": ["https://linkedin.com/in/roshini-m"], "text": {"maxCharacters": 1500}}
    assert hit.photo == PHOTO and hit.education[0].school == "Government College of Engineering, Salem"


def test_contents_missing_is_none():
    exa, _ = capture(body={"results": [], "statuses": [{"id": "x", "status": "error"}]})
    assert exa.contents("https://linkedin.com/in/x") is None
