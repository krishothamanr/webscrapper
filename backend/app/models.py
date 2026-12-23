from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, BeforeValidator, StringConstraints, model_validator
from pydantic.json_schema import SkipJsonSchema

from app.links import EMAIL_RE

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
OptText = Annotated[Text | None, BeforeValidator(lambda v: (v.strip() or None) if isinstance(v, str) else v)]

def web_url(v: object) -> str | None:
    """A typed profile link: http(s) only, `https://` added when left out; anything else is refused."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if not isinstance(v, str):
        raise ValueError("Link must be text")
    v = v.strip()
    if "://" not in v and not v.lower().startswith(("javascript:", "data:", "file:", "mailto:")):
        v = f"https://{v}"
    try:
        u = urlsplit(v)
        ok = u.scheme in ("http", "https") and bool(u.hostname) and not u.username
    except ValueError:
        ok = False
    if not ok:
        raise ValueError("Links must be web addresses (https://…)")
    return v


def web_url_or_none(v: object) -> str | None:
    try:
        return web_url(v)
    except ValueError:
        return None


WebUrl = Annotated[Annotated[str, StringConstraints(max_length=300)] | None, BeforeValidator(web_url)]
SafeUrl = Annotated[Annotated[str, StringConstraints(max_length=300)] | None, BeforeValidator(web_url_or_none)]

PHOTO_HOSTS = {"media.licdn.com", "avatars.githubusercontent.com"}


def safe_photo(v: object) -> str | None:
    """Keep only https photo links on LinkedIn's or GitHub's image hosts; anything else becomes no photo."""
    if not isinstance(v, str) or len(v) > 1000:
        return None
    u = urlsplit(v)
    try:
        port = u.port
    except ValueError:
        return None
    return v if u.scheme == "https" and u.hostname in PHOTO_HOSTS and port is None and not u.username else None


PhotoUrl = Annotated[str | None, BeforeValidator(safe_photo)]


def clean_email(v: object) -> str | None:
    """Same cleaning as the search box: trailing punctuation off, lower case, must be a whole email address."""
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError("Email must be text")
    v = v.strip().rstrip(".,;").casefold()
    if not v:
        return None
    if not EMAIL_RE.fullmatch(v):
        raise ValueError("That doesn't look like an email address")
    return v


class LookupRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)] | None = None
    email: Annotated[Annotated[str, StringConstraints(max_length=254)] | None, BeforeValidator(clean_email)] = None
    company: OptText = None
    city: OptText = None
    role: OptText = None
    github_url: WebUrl = None
    linkedin_url: WebUrl = None
    portfolio_url: WebUrl = None

    @model_validator(mode="after")
    def _has_a_clue(self):
        if not (self.name or self.email or self.github_url or self.linkedin_url or self.portfolio_url):
            raise ValueError("Give a name, email or profile link")
        return self


class SearchText(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class Sourced(BaseModel):
    value: str
    source_url: str


class Experience(BaseModel):
    title: str
    company: str
    start: str | None = None
    end: str | None = None
    description: str | None = None
    source_url: str


class Education(BaseModel):
    school: str
    degree: str | None = None
    start: str | None = None
    end: str | None = None
    source_url: str


class Candidate(BaseModel):
    id: str
    name: Text
    headline: OptText = None
    location: OptText = None
    linkedin_url: SafeUrl = None
    github_url: SafeUrl = None
    portfolio_url: SafeUrl = None
    linkedin_github: SafeUrl = None
    why: Text
    # Filled from search data after the LLM groups results, never by the LLM.
    experience: SkipJsonSchema[list[Experience]] = []
    education: SkipJsonSchema[list[Education]] = []
    photo_url: SkipJsonSchema[PhotoUrl] = None
    from_link: SkipJsonSchema[bool] = False
    email_match: SkipJsonSchema[bool] = False
    linkedin_via: SkipJsonSchema[str | None] = None
    pinned: bool = False


class CandidatesResponse(BaseModel):
    candidates: list[Candidate]
    search_id: str


class GitHubStats(BaseModel):
    username: str
    url: str
    public_repos: int
    followers: int
    total_stars: int
    top_languages: list[str]
    confirmed_by: Literal["you-provided", "self-linked", "links-back", "same-email", "verified"] = "self-linked"
    source_url: str = ""
    also: list[str] = []


class PossibleLinkedIn(BaseModel):
    url: str
    name: str
    headline: str | None = None
    photo_url: PhotoUrl = None
    clues: list[str]


class PossibleGitHub(BaseModel):
    username: str
    url: str
    public_repos: int
    updated_at: str | None = None
    clues: list[str]


class Project(BaseModel):
    name: str
    description: str | None = None
    languages: list[str]
    stars: int
    url: str
    updated_at: str


class OtherLink(BaseModel):
    platform: str
    url: str
    confirmed_by: Literal["self-linked", "search-match"]
    source_url: str


class Point(BaseModel):
    text: str
    evidence: str
    source_url: str


class Analysis(BaseModel):
    level: Literal["Beginner", "Intermediate", "Advanced"]
    level_reason: str
    strengths: list[Point]
    gaps: list[Point]
    unclear: list[str]
    pitch_areas: list[str]


class Profile(BaseModel):
    name: str
    photo_url: PhotoUrl = None
    headline: Sourced | None = None
    location: Sourced | None = None
    email: Sourced | None = None
    email_provided: str | None = None
    phone: Sourced | None = None
    summary: str | None = None
    analysis: Analysis | None = None
    linkedin_url: str | None = None
    linkedin_via: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    experience: list[Experience] = []
    education: list[Education] = []
    skills: list[Sourced] = []
    github: GitHubStats | None = None
    possible_github: list[PossibleGitHub] = []
    possible_linkedin: list[PossibleLinkedIn] = []
    hidden_github: list[str] = []
    projects: list[Project] = []
    other_links: list[OtherLink] = []
    sources: list[str] = []
    notes: list[str] = []


StepKey = Literal["github", "linkedin", "portfolio", "links", "summary"]

STEP_LABELS: dict[StepKey, str] = {
    "github": "Finding GitHub",
    "linkedin": "Reading LinkedIn",
    "portfolio": "Reading portfolio",
    "links": "Finding coding profiles",
    "summary": "Writing summary and analysis",
}


class Step(BaseModel):
    key: StepKey
    label: str
    state: Literal["pending", "running", "done", "skipped"]
    note: str | None = None


class Job(BaseModel):
    id: str
    status: Literal["running", "done", "error"]
    steps: list[Step]
    profile: Profile | None = None
    error: str | None = None
