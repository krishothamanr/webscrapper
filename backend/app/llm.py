import json
import re

import openai
from pydantic import BaseModel, ValidationError

from app.links import normalize_url
from app.models import Candidate, LookupRequest, Profile
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import SearchHit

MAX_TEXT = 12000

RULES = (
    "Use only facts present in the given text. Use null when something is not stated. "
    "Never guess and never add outside knowledge. Reply with JSON matching the schema."
)

GROUP_RULES = (
    " The input is web search results and GitHub users for a person lookup. Merge results that are the same person, "
    "rank people by how well they match the given details, return at most 10, and copy URLs exactly as given. "
    "`why` is one short sentence citing the matching detail. `id` can be any string."
)


class ExperienceFact(BaseModel):
    title: str
    company: str
    start: str | None
    end: str | None
    description: str | None


class EducationFact(BaseModel):
    school: str
    degree: str | None
    start: str | None
    end: str | None


class LinkedInFacts(BaseModel):
    headline: str | None
    location: str | None
    email: str | None
    phone: str | None
    website: str | None
    experience: list[ExperienceFact]
    education: list[EducationFact]
    skills: list[str]


class PortfolioFacts(BaseModel):
    headline: str | None
    email: str | None
    phone: str | None
    skills: list[str]


class CandidateList(BaseModel):
    candidates: list[Candidate]


URL_FIELDS = ("linkedin_url", "github_url", "portfolio_url")


def keep_known_urls(candidates: list[Candidate], known: set[str]) -> list[Candidate]:
    known = {normalize_url(u) for u in known}
    kept = []
    for c in candidates:
        clean = {f: getattr(c, f) if getattr(c, f) and normalize_url(getattr(c, f)) in known else None for f in URL_FIELDS}
        if any(clean.values()):
            kept.append(c.model_copy(update=clean))
    return [c.model_copy(update={"id": f"c{i}"}) for i, c in enumerate(kept[:10], 1)]


PHONE_RE = re.compile(r"\+?\d[\d\s().-]{5,}\d")


def verbatim_or_none(value: str | None, source_text: str) -> str | None:
    if not value:
        return None
    if "@" in value:
        return value if value.strip().casefold() in source_text.casefold() else None
    digits = re.sub(r"\D", "", value)
    if len(digits) < 7:
        return None
    tail = digits[-10:]
    return value if any(tail in re.sub(r"\D", "", m) for m in PHONE_RE.findall(source_text)) else None


class LLM:
    def __init__(self, client: openai.OpenAI, model: str):
        self.client = client
        self.model = model

    def _complete(self, system: str, user: str, response_format: dict | None = None) -> str:
        kw = {"response_format": response_format} if response_format else {}
        try:
            r = self.client.chat.completions.create(
                model=self.model,
                temperature=0,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **kw,
            )
        except openai.RateLimitError as e:
            raise SourceLimitError("LLM") from e
        except openai.APIError as e:
            raise SourceUnavailable("LLM", str(e)) from e
        return r.choices[0].message.content or ""

    def _ask[T: BaseModel](self, schema: type[T], system: str, user: str) -> T:
        fmt = {"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()}}
        for _ in range(2):
            try:
                return schema.model_validate_json(self._complete(system, user, fmt))
            except ValidationError:
                continue
        raise SourceUnavailable("LLM", f"invalid {schema.__name__} reply")

    def group_candidates(self, req: LookupRequest, hits: list[SearchHit], gh_users: list[dict]) -> list[Candidate]:
        payload = {
            "looking_for": req.model_dump(exclude_none=True),
            "search_results": [{"url": h.url, "title": h.title, "text": h.text[:1500]} for h in hits],
            "github_users": [
                {k: u.get(k) for k in ("login", "name", "html_url", "blog", "company", "location", "bio")} for u in gh_users
            ],
        }
        return self._ask(CandidateList, RULES + GROUP_RULES, json.dumps(payload)).candidates

    def extract_linkedin(self, text: str) -> LinkedInFacts:
        return self._ask(LinkedInFacts, RULES + " The text is a LinkedIn profile PDF export.", text[:MAX_TEXT])

    def extract_portfolio(self, text: str) -> PortfolioFacts:
        return self._ask(PortfolioFacts, RULES + " The text is the person's own portfolio website.", text[:MAX_TEXT])

    def write_summary(self, profile: Profile) -> str:
        system = (
            "Write a 3-4 line professional summary of this person using only the profile JSON given. "
            "No outside knowledge, no guesses, no praise that the facts do not support. Plain text only."
        )
        return self._complete(system, profile.model_dump_json(exclude={"sources", "notes"})).strip()
