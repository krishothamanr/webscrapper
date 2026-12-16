from dataclasses import dataclass

import httpx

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


class ExaClient:
    def __init__(self, http: httpx.Client, api_key: str):
        self.http = http
        self.api_key = api_key

    def _search(self, body: dict) -> list[SearchHit]:
        body["contents"] = {"text": {"maxCharacters": 1500}}
        r = send("Exa", self.http, "POST", URL, json=body, headers={"x-api-key": self.api_key})
        if r.status_code == 404:
            raise SourceUnavailable("Exa", "HTTP 404")
        return [SearchHit(h["url"], h.get("title") or "", h.get("text") or "") for h in r.json().get("results", [])]

    def people(self, query: str) -> list[SearchHit]:
        return self._search({"query": query, "category": "people", "objective": PEOPLE_OBJECTIVE})

    def on_domains(self, query: str, domains: list[str]) -> list[SearchHit]:
        return self._search({"query": query, "includeDomains": domains, "objective": CODING_OBJECTIVE})
