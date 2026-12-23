from dataclasses import dataclass, field
from datetime import date

import httpx

from app.models import Education, Experience, safe_photo
from app.sources.errors import SourceUnavailable, send

URL = "https://api.exa.ai/search"

PEOPLE_OBJECTIVE = (
    "Find the professional profile pages (LinkedIn first, then personal sites) of the person described. "
    "Exclude other people who only share the name. Pull the person's name, headline, company or college, and location."
)
CODING_OBJECTIVE = (
    "Find this person's own profile pages on these coding sites. "
    "Exclude profiles of other people with the same name. Pull the profile owner's name, location and affiliation."
)


@dataclass
class SearchHit:
    url: str
    title: str
    text: str
    experience: list[Experience] = field(default_factory=list)
    education: list[Education] = field(default_factory=list)
    photo: str | None = None


def _when(value: str | None) -> str | None:
    """Exa dates are "2019" or "2023-08-01"; show them as "2019" or "Aug 2023"."""
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10]).strftime("%b %Y") if len(value) >= 10 else value
    except ValueError:
        return value


def _name(org) -> str | None:
    return (org.get("name") if isinstance(org, dict) else org) or None


def _hit(h: dict) -> SearchHit:
    url = h["url"]
    person = next((e.get("properties") or {} for e in h.get("entities") or [] if e.get("type") == "person"), {})
    experience = [
        Experience(title=w["title"], company=company, start=_when((w.get("dates") or {}).get("from")),
                   end=_when((w.get("dates") or {}).get("to")) or ("Present" if (w.get("dates") or {}).get("from") else None), source_url=url)
        for w in person.get("workHistory") or [] if w.get("title") and (company := _name(w.get("company")))
    ]
    education = [
        Education(school=school, degree=e.get("degree") or None, start=_when((e.get("dates") or {}).get("from")),
                  end=_when((e.get("dates") or {}).get("to")), source_url=url)
        for e in person.get("educationHistory") or [] if (school := _name(e.get("institution")))
    ]
    # LinkedIn's grey default avatar lives on static.licdn.com, so safe_photo drops it.
    return SearchHit(url, h.get("title") or "", h.get("text") or "", experience, education, safe_photo(h.get("image")))


class ExaClient:
    def __init__(self, http: httpx.Client, api_key: str):
        self.http = http
        self.api_key = api_key

    def _search(self, body: dict) -> list[SearchHit]:
        body["contents"] = {"text": {"maxCharacters": 1500}}
        r = send("Exa", self.http, "POST", URL, json=body, headers={"x-api-key": self.api_key})
        if r.status_code == 404:
            raise SourceUnavailable("Exa", "HTTP 404")
        return [_hit(h) for h in r.json().get("results", [])]

    def people(self, query: str) -> list[SearchHit]:
        return self._search({"query": query, "category": "people", "objective": PEOPLE_OBJECTIVE})

    def on_domains(self, query: str, domains: list[str]) -> list[SearchHit]:
        return self._search({"query": query, "includeDomains": domains, "objective": CODING_OBJECTIVE})

    def contents(self, url: str) -> SearchHit | None:
        """One page (such as a LinkedIn profile) read by its link; None when Exa can't open it."""
        r = send("Exa", self.http, "POST", "https://api.exa.ai/contents",
                 json={"urls": [url], "text": {"maxCharacters": 1500}}, headers={"x-api-key": self.api_key})
        body = r.json()
        if any(st.get("status") != "success" for st in body.get("statuses", [])):
            return None
        results = body.get("results", [])
        return _hit(results[0]) if results else None
