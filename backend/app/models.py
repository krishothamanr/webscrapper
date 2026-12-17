from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
OptText = Annotated[Text | None, BeforeValidator(lambda v: (v.strip() or None) if isinstance(v, str) else v)]


class LookupRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    company: OptText = None
    city: OptText = None
    role: OptText = None
    github_url: OptText = None
    linkedin_url: OptText = None
    portfolio_url: OptText = None


class SearchText(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=500)]


class Candidate(BaseModel):
    id: str
    name: Text
    headline: OptText = None
    location: OptText = None
    role: OptText = None
    company: OptText = None
    education: OptText = None
    about: OptText = None
    linkedin_url: OptText = None
    github_url: OptText = None
    portfolio_url: OptText = None
    linkedin_github: OptText = None
    why: Text
    pinned: bool = False


class CandidatesResponse(BaseModel):
    candidates: list[Candidate]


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


class GitHubStats(BaseModel):
    username: str
    url: str
    public_repos: int
    followers: int
    total_stars: int
    top_languages: list[str]
    confirmed_by: Literal["you-provided", "self-linked", "links-back", "same-email"] = "self-linked"
    source_url: str = ""
    also: list[str] = []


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
    headline: Sourced | None = None
    location: Sourced | None = None
    email: Sourced | None = None
    phone: Sourced | None = None
    summary: str | None = None
    analysis: Analysis | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    experience: list[Experience] = []
    education: list[Education] = []
    skills: list[Sourced] = []
    github: GitHubStats | None = None
    possible_github: list[PossibleGitHub] = []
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
