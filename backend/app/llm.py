import json
import re

import openai
from pydantic import BaseModel, ValidationError

from app.links import EMAIL_RE, PERSONAL_MAIL, normalize_url
from app.models import Analysis, Candidate, LookupRequest, Profile, web_url_or_none
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import SearchHit

MAX_TEXT = 12000
HIT_TEXT = 800

RULES = (
    "Use only facts present in the given text. Use null when something is not stated. "
    "Never guess and never add outside knowledge. Reply with JSON matching the schema."
)

GROUP_RULES = (
    " The input is web search results and GitHub users for a person lookup. Merge web results that are the same person. "
    "Never put a GitHub user on a web result's row because the names look alike: set `github_url` on a web result only "
    "when that result's text contains that GitHub URL, or the GitHub user's blog or bio contains that result's URL. "
    "Every other GitHub user is its own row with only `github_url` set. "
    "Skip results that are not about one person, such as college, company, news or directory pages. "
    "A result's `work` and `education` lists are its LinkedIn history; a college or employer named there counts as a match "
    "just like one in the text, and short forms mean the same place (Govt = Government, Engg = Engineering). "
    "Rank people by how well they match the given details, return at most 10, and copy URLs exactly as given. "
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
    name: str | None
    headline: str | None
    location: str | None
    email: str | None
    phone: str | None
    website: str | None
    experience: list[ExperienceFact]
    education: list[EducationFact]
    skills: list[str]


class PortfolioFacts(BaseModel):
    name: str | None = None
    headline: str | None
    email: str | None
    phone: str | None
    skills: list[str]


class CandidateList(BaseModel):
    candidates: list[Candidate]


class QueryFields(BaseModel):
    name: str | None
    email: str | None
    company: str | None
    city: str | None
    role: str | None
    github_url: str | None
    linkedin_url: str | None
    portfolio_url: str | None


PARSE_RULES = (
    "Turn a recruiter's one-line description of a person into search fields. Understand what they mean, not just the words: "
    "write common short forms of organisation words in full and in title case (govt or gov -> Government, engg -> Engineering, "
    "univ -> University, inst -> Institute, clg or coll -> College, tech -> Technology), so 'govt college of engg' becomes "
    "'Government College of Engineering'. Keep an acronym such as CIT or SRM exactly as typed unless the text says what it stands for, "
    "since one acronym can mean several colleges. Never change the person's name, never fix name spellings and never add a detail "
    "that was not stated. Use null when a field is not stated. "
    "`name`: the person's name only. `company`: their current employer if stated, otherwise their college. "
    "`city`: their town or city. `role`: every other detail about them in a few comma-separated words, "
    "such as job title, degree, branch, college when `company` holds the employer, and skills. "
    "Link fields only for links in the text. "
    "The name may be missing: a search can be only an email or only a profile link. `email`: an email address exactly as typed. "
    "When no name is typed but an email is, guess the name from the part before @ (sridevi.k -> Sridevi K), or null if it is not a name. "
    "When the email's domain belongs to an organisation rather than a personal mail provider, put the organisation's name in "
    "`company` unless one was typed (zoho.com -> Zoho). Reply with JSON matching the schema."
)


URL_FIELDS = ("linkedin_url", "github_url", "portfolio_url")


def _join_split_company(text: str, company: str | None, role: str | None) -> tuple[str | None, str | None]:
    """Undo a split organisation name: company "hcl" + role "guvi" typed side by side as "hcl guvi" is one company."""
    if not company or not role:
        return company, role
    first, *rest = [r.strip() for r in role.split(",")]
    m = re.search(rf"(?<!\w){re.escape(company)}\s+{re.escape(first)}(?!\w)", text, re.IGNORECASE)
    if not m:
        return company, role
    return m.group(0), ", ".join(rest) or None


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


SUMMARY_RULES = (
    "You assess a person's professional profile for a course advisor. Use only the profile JSON given; "
    "no outside knowledge, no guesses, no praise the facts do not support. "
    "An empty list or null means that source was not checked, not that the person lacks it. "
    "`summary`: 3-4 plain-text lines that state their level and their main gaps. "
    "`level`: Beginner (student or fresher, small personal projects), Intermediate (some professional work or "
    "substantial projects), Advanced (several years of professional work or widely used projects); "
    "`level_reason` is one short sentence citing the facts. "
    "`strengths`: up to 5 technical skills or areas the evidence shows they are good at. "
    "`gaps`: up to 4 technical skills the evidence shows they are missing or early in, judged only from what is "
    "present, e.g. every repo and job is front-end, so backend is a gap. Never a gap because a list is empty, and never "
    "frameworks, testing, tools or soft skills that repo names, languages and descriptions cannot show; those go in `unclear`. "
    "Each strength and gap has one short `evidence` sentence and a `source_url` copied exactly from a source_url or url in the profile. "
    "`unclear`: up to 4 areas that matter for their path but the profile cannot show. "
    "`pitch_areas`: up to 3 skill areas to learn next, from the gaps, 1-4 words each, e.g. \"Backend development\". "
    "Reply with JSON matching the schema."
)


class SummaryReply(BaseModel):
    summary: str
    analysis: Analysis


URL_KEYS = {"source_url", "url", "linkedin_url", "github_url", "portfolio_url"}


def profile_sources(value) -> set[str]:
    if isinstance(value, dict):
        return {u for k, v in value.items() for u in ({v} if k in URL_KEYS and isinstance(v, str) else profile_sources(v))}
    if isinstance(value, list):
        return {u for v in value for u in profile_sources(v)}
    return set()


def _hit_payload(h: SearchHit) -> dict:
    out = {"url": h.url, "title": h.title, "text": h.text[:HIT_TEXT]}
    if h.experience:
        out["work"] = [f"{e.title} at {e.company}" + (f" ({e.start} - {e.end or ''})" if e.start else "") for e in h.experience[:4]]
    if h.education:
        out["education"] = [", ".join(filter(None, (e.school, e.degree, "-".join(filter(None, (e.start, e.end)))))) for e in h.education[:3]]
    return out


# A plain name search already sends about 17k characters to the grouping step, close to the free LLM tier's
# per-request token cap; extra pages found by email only join while the whole request stays under this.
GROUP_BUDGET = 15_000


def group_payload(req: LookupRequest, hits: list[SearchHit], gh_users: list[dict]) -> dict:
    return {
        "looking_for": req.model_dump(exclude_none=True),
        "search_results": [_hit_payload(h) for h in hits],
        "github_users": [{k: u.get(k) for k in ("login", "name", "html_url", "blog", "company", "location", "bio")} for u in gh_users],
    }


def extras_that_fit(req: LookupRequest, hits: list[SearchHit], gh_users: list[dict], extra: list[SearchHit]) -> list[SearchHit]:
    """The extra pages that can join `hits` while the grouping request stays under GROUP_BUDGET characters,
    so adding an email never makes a search's request bigger than is safe."""
    kept: list[SearchHit] = []
    for h in extra:
        if len(json.dumps(group_payload(req, hits + kept + [h], gh_users))) > GROUP_BUDGET:
            break
        kept.append(h)
    return kept


class LLM:
    def __init__(self, client: openai.OpenAI, model: str, small_model: str | None = None, reasoning_effort: str | None = None):
        self.client = client
        self.model = model
        self.small_model = small_model or model
        self.reasoning_effort = reasoning_effort

    def _complete(self, system: str, user: str, response_format: dict | None = None, model: str | None = None) -> str:
        model = model or self.model
        kw = {"response_format": response_format} if response_format else {}
        effort = self.reasoning_effort or ("low" if "gpt-oss" in model else None)
        if effort:
            kw["reasoning_effort"] = effort
        try:
            r = self.client.chat.completions.create(
                model=model,
                temperature=0,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                **kw,
            )
        except openai.RateLimitError as e:
            if model != self.small_model:
                return self._complete(system, user, response_format, self.small_model)
            raise SourceLimitError("LLM") from e
        except openai.APIError as e:
            raise SourceUnavailable("LLM", str(e)) from e
        return r.choices[0].message.content or ""

    def _ask[T: BaseModel](self, schema: type[T], system: str, user: str, model: str | None = None) -> T:
        fmt = {"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()}}
        for _ in range(2):
            try:
                return schema.model_validate_json(self._complete(system, user, fmt, model))
            except ValidationError:
                continue
        raise SourceUnavailable("LLM", f"invalid {schema.__name__} reply")

    def parse_query(self, text: str) -> LookupRequest | None:
        f = self._ask(QueryFields, PARSE_RULES, text, self.small_model)
        typed = text.casefold()
        links = {k: getattr(f, k) for k in URL_FIELDS if getattr(f, k) and normalize_url(getattr(f, k)).split("://")[1].casefold() in typed}
        links = {k: v for k, v in links.items() if web_url_or_none(v)}
        email = (f.email or "").strip().rstrip(".,;").casefold()
        email = email if EMAIL_RE.fullmatch(email) and email in typed else None
        name = (f.name or "").strip()
        words = re.findall(r"[^\W\d_]+", name.casefold())
        if not any(w in typed for w in words):
            local = email.split("@")[0] if email else ""
            name = name if words and all(w in local for w in words) else ""
        company, role = _join_split_company(text, f.company, f.role)
        if company and email and email.split("@")[1] in PERSONAL_MAIL and company.casefold() not in typed.replace(email, " "):
            company = None
        if len(name) < 2:
            name = ""
        if not (name or email or links):
            return None
        return LookupRequest(name=name[:100] or None, email=email, company=company, city=f.city, role=role, **links)

    def group_candidates(self, req: LookupRequest, hits: list[SearchHit], gh_users: list[dict]) -> list[Candidate]:
        return self._ask(CandidateList, RULES + GROUP_RULES, json.dumps(group_payload(req, hits, gh_users))).candidates

    def extract_linkedin(self, text: str) -> LinkedInFacts:
        return self._ask(LinkedInFacts, RULES + " The text is a LinkedIn profile PDF export or a resume. `name` is the person's full name.", text[:MAX_TEXT])

    def extract_portfolio(self, text: str) -> PortfolioFacts:
        return self._ask(PortfolioFacts, RULES + " The text is the person's own portfolio website.", text[:MAX_TEXT])

    def write_summary(self, profile: Profile) -> tuple[str, Analysis]:
        facts = profile.model_dump(exclude={"sources", "notes", "summary", "analysis"})
        r = self._ask(SummaryReply, SUMMARY_RULES, json.dumps(facts))
        known = profile_sources(facts)
        a = r.analysis
        return r.summary.strip(), a.model_copy(update={
            "strengths": [x for x in a.strengths if x.source_url in known][:5],
            "gaps": [x for x in a.gaps if x.source_url in known][:4],
            "pitch_areas": a.pitch_areas[:3],
        })
