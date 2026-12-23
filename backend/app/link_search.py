import re
from typing import TYPE_CHECKING, Literal

from app.links import github_logins, harvest_links, linkedin_slug, linkedin_slugs, normalize_url
from app.links import normalize_name, org_mentioned
from app.models import Candidate, LookupRequest, PossibleLinkedIn, Profile, safe_photo
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import SearchHit
from app.sources.github import GitHubClient, username_from_url

if TYPE_CHECKING:
    from app.pipeline import Sources

VIA_GITHUB = "Linked from their GitHub"
VIA_LINKEDIN = "Their LinkedIn links this GitHub"


class LinkError(LookupError):
    def __init__(self, kind: Literal["GitHub", "LinkedIn"]):
        super().__init__(kind)
        self.kind = kind


def _title_name(title: str) -> str:
    return re.split(r"\s+[-|–]\s+", title, maxsplit=1)[0].strip()


def linked_candidate(req: LookupRequest, s: "Sources") -> Candidate | None:
    """The person a typed GitHub, LinkedIn or portfolio link points at, as the first candidate."""
    fields: dict = {}
    names: list[str | None] = []
    if req.linkedin_url:
        hit = s.exa.contents(req.linkedin_url)
        if not hit:
            raise LinkError("LinkedIn")
        names.append(_title_name(hit.title))
        fields |= {"linkedin_url": req.linkedin_url, "experience": hit.experience, "education": hit.education, "photo_url": hit.photo}
    if req.github_url:
        login = username_from_url(req.github_url)
        user = s.github.user(login) if login else None
        if not user:
            raise LinkError("GitHub")
        names.append(user.get("name") or user["login"])
        fields |= {"github_url": user["html_url"], "location": user.get("location")}
        fields.setdefault("photo_url", None)
        fields["photo_url"] = fields["photo_url"] or safe_photo(user.get("avatar_url"))
    if not fields and req.portfolio_url:
        text = s.read_page(req.portfolio_url)
        found = s.llm.extract_portfolio(text).name if text else None
        found = found if found and found.strip().casefold() in text.casefold() else None
        names.append(found)
        fields["portfolio_url"] = req.portfolio_url
    name = next((n for n in names if n), None) or req.name
    if not name:
        return None
    c = Candidate(id="l1", name=name, why="From your link", from_link=True, **fields)
    return _linkedin_from_github(c, user, s) if req.github_url and not req.linkedin_url else c


def user_links(user: dict, gh: GitHubClient | None = None) -> tuple[set[str], set[str]]:
    """The URLs and LinkedIn slugs a GitHub user links to from their blog, bio and social accounts."""
    raw = [user.get("blog") or "", *harvest_links(user.get("bio") or ""), *(gh.social_accounts(user["login"]) if gh else [])]
    urls = {normalize_url(u) for u in raw if u}
    return urls, linkedin_slugs(" ".join(raw) + " " + (user.get("bio") or ""))


def _with_linkedin(c: Candidate, hit: SearchHit, url: str, via: str) -> Candidate:
    return c.model_copy(update={
        "linkedin_url": url, "experience": hit.experience, "education": hit.education,
        "photo_url": safe_photo(hit.photo) or c.photo_url, "linkedin_via": via, "why": f"{c.why} · {via}",
    })


def _linkedin_from_github(c: Candidate, user: dict, s: "Sources") -> Candidate:
    """Add the one LinkedIn profile this GitHub user links to, when it can be read."""
    _, slugs = user_links(user, s.github)
    if len(slugs) != 1:
        return c
    url = f"https://linkedin.com/in/{next(iter(slugs))}"
    hit = s.exa.contents(url)
    return _with_linkedin(c, hit, url, VIA_GITHUB) if hit else c


def linkedin_mentioning(c: Candidate, hits: list[SearchHit]) -> Candidate:
    """Add the one LinkedIn search result whose text links this card's GitHub."""
    login = (username_from_url(c.github_url or "") or "").casefold()
    found = {
        slug: h for h in hits
        if (slug := linkedin_slug(h.url)) and login in {x.casefold() for x in github_logins(h.text)}
    }
    if not login or len(found) != 1:
        return c
    hit = next(iter(found.values()))
    return _with_linkedin(c, hit, hit.url, VIA_LINKEDIN)


def possible_linkedins(p: Profile, req: LookupRequest, s: "Sources") -> list[PossibleLinkedIn]:
    """LinkedIn people with this profile's name, for a profile that has none; unverified, up to 3."""
    city = req.city or (p.location.value if p.location else None)
    query = " ".join(x for x in (p.name, req.company, city) if x)
    try:
        hits = s.exa.people(query)
    except (SourceLimitError, SourceUnavailable):
        return []
    tokens = [t for t in re.findall(r"\w+", normalize_name(p.name)) if len(t) > 1]
    found: dict[str, PossibleLinkedIn] = {}
    for h in hits:
        slug = linkedin_slug(h.url)
        name = _title_name(h.title)
        if not slug or slug in found or not tokens or not all(t in re.findall(r"\w+", normalize_name(name)) for t in tokens):
            continue
        about = normalize_name(f"{h.title} {h.text}")
        clues = ["name"] + (["city"] if city and normalize_name(city) in about else []) + (
            ["company"] if req.company and org_mentioned(req.company, f"{h.title} {h.text}") else [])
        rest = h.title[len(name):].strip(" -|–")
        found[slug] = PossibleLinkedIn(url=f"https://linkedin.com/in/{slug}", name=name, headline=rest.removesuffix("LinkedIn").strip(" -|–") or None,
                                       photo_url=safe_photo(h.photo), clues=clues)
    return sorted(found.values(), key=lambda x: -len(x.clues))[:3]
