import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from app.links import ALLOWED_PLATFORMS, PersonClues, github_logins, harvest_links, host_of, normalize_url, platform_of, search_hit_matches
from app.llm import LLM, keep_known_urls, verbatim_or_none
from app.models import STEP_LABELS, Candidate, Education, Experience, LookupRequest, OtherLink, Profile, Sourced, Step, StepKey
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import ExaClient
from app.sources.github import GitHubClient, summarize, username_from_url
from app.sources.linkedin_pdf import pdf_text

NOT_PORTFOLIO = {"linkedin.com", "github.com", *ALLOWED_PLATFORMS}
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
THIN_DATA = "Not enough data to judge strengths and gaps. Upload their LinkedIn PDF."
NO_GITHUB = "No GitHub account found"
PDF_HINT = ". Upload their LinkedIn PDF to check for a linked GitHub."
SEVERAL_GITHUB = "Several GitHub accounts match this name. Add their GitHub link or upload their LinkedIn PDF."


@dataclass
class Sources:
    exa: ExaClient
    github: GitHubClient
    read_page: Callable[[str], str | None]
    llm: LLM


def find_candidates(req: LookupRequest, s: Sources) -> list[Candidate]:
    if req.github_url or req.linkedin_url:
        return [Candidate(
            id="c1", name=req.name, location=req.city, linkedin_url=req.linkedin_url, github_url=req.github_url,
            portfolio_url=req.portfolio_url, why="Link you provided", pinned=True,
        )]
    query = " ".join(x for x in (req.name, req.role, req.company, req.city) if x)
    results, errors = [], []
    for fetch in (lambda: s.exa.people(query), lambda: s.github.search_users(req.name)):
        try:
            results.append(fetch())
        except (SourceLimitError, SourceUnavailable) as e:
            results.append([])
            errors.append(e)
    if len(errors) == 2:
        raise errors[0]
    hits, users = results
    if not hits and not users:
        return []
    known = {h.url for h in hits} | {u["html_url"] for u in users} | {u["blog"] for u in users if u.get("blog")}
    texts = {normalize_url(h.url): h.text for h in hits}
    return [
        c.model_copy(update={"linkedin_github": _first_github(texts.get(normalize_url(c.linkedin_url)) if c.linkedin_url else None)})
        for c in keep_known_urls(s.llm.group_candidates(req, hits, users), known)
    ]


def _first_github(text: str | None) -> str | None:
    logins = github_logins(text or "")
    return f"https://github.com/{logins[0]}" if logins else None


class Skip(Exception):
    pass


@dataclass
class _State:
    username: str | None = None
    blog: str | None = None
    website: str | None = None
    found: list[tuple[str, str]] = field(default_factory=list)
    pages: dict[str, str | None] = field(default_factory=dict)
    contacts: dict[str, tuple[str | None, str | None, str, str]] = field(default_factory=dict)


def _portfolio_url(url: str | None) -> str | None:
    if not url:
        return None
    host = host_of(url)
    return None if any(host == d or host.endswith("." + d) for d in NOT_PORTFOLIO) else normalize_url(url)


def _add_skills(p: Profile, skills: list[str], source: str) -> None:
    have = {sk.value.casefold() for sk in p.skills}
    for sk in skills:
        if sk.strip() and sk.casefold() not in have:
            have.add(sk.casefold())
            p.skills.append(Sourced(value=sk.strip(), source_url=source))


def _github_proof(user: dict, c: Candidate, req: LookupRequest, own: list[tuple[str, str]]) -> Literal["link", "email", "name"] | None:
    mine = {normalize_url(u) for u in (req.portfolio_url, c.portfolio_url, req.linkedin_url, c.linkedin_url) if u}
    theirs = {normalize_url(user["blog"])} if user.get("blog") else set()
    if mine & (theirs | set(harvest_links(user.get("bio") or ""))):
        return "link"
    email = (user.get("email") or "").casefold()
    if email and any(email in {e.casefold() for e in EMAIL_RE.findall(text)} for text, _ in own):
        return "email"
    about = " ".join(x for x in (user.get("company"), user.get("location"), user.get("bio")) if x)
    city = req.city or c.location
    names = dict.fromkeys((req.name, c.name))
    if user.get("name") and any(search_hit_matches(PersonClues(n, req.company, city, None, None), user["name"], about) for n in names):
        return "name"
    return None


def _find_github(c: Candidate, req: LookupRequest, own: list[tuple[str, str]], gh: GitHubClient) -> tuple[dict, str, str, list[str]] | None:
    if req.github_url and (login := username_from_url(req.github_url)) and (user := gh.user(login)):
        return user, "you-provided", req.github_url, []
    linked = {}
    for text, source in own:
        for login in github_logins(text):
            linked.setdefault(login.casefold(), (login, source))
    accounts = [(user, source) for login, source in list(linked.values())[:3] if (user := gh.user(login))]
    if accounts:
        accounts.sort(key=lambda a: -a[0].get("public_repos", 0))
        (user, source), rest = accounts[0], accounts[1:]
        return user, "self-linked", source, [u["html_url"] for u, _ in rest]

    def suggested():
        if (login := username_from_url(c.github_url or "")) and (user := gh.user(login)):
            yield user
        yield from gh.search_users(c.name)

    by_name = {}
    for user in suggested():
        how = _github_proof(user, c, req, own)
        if how == "link":
            return user, "self-linked", user["html_url"], []
        if how == "email":
            return user, "search-match", user["html_url"], []
        if how == "name":
            by_name[user["login"].casefold()] = user
    if len(by_name) > 1:
        raise Skip(SEVERAL_GITHUB)
    return next(((u, "search-match", u["html_url"], []) for u in by_name.values()), None)


def _collect_sources(value) -> set[str]:
    if isinstance(value, dict):
        return {u for k, v in value.items() for u in ({v} if k == "source_url" and isinstance(v, str) else _collect_sources(v))}
    if isinstance(value, list):
        return {u for v in value for u in _collect_sources(v)}
    return set()


def build_profile(c: Candidate, req: LookupRequest, linkedin_pdf: bytes | None, s: Sources, on_step: Callable[[Step], None]) -> Profile:
    p = Profile(name=c.name, linkedin_url=c.linkedin_url)
    st = _State()
    li_source = c.linkedin_url or "uploaded LinkedIn PDF"
    pdf = pdf_text(linkedin_pdf) if linkedin_pdf else None

    def page(url: str) -> str | None:
        if url not in st.pages:
            st.pages[url] = s.read_page(url)
        return st.pages[url]

    def github():
        own = [(text, li_source) for text in (pdf, c.linkedin_github) if text]
        for url in dict.fromkeys(filter(None, map(_portfolio_url, (req.portfolio_url, c.portfolio_url)))):
            if text := page(url):
                own.append((text, url))
        found = _find_github(c, req, own, s.github)
        if not found:
            raise Skip(NO_GITHUB + ("" if linkedin_pdf else PDF_HINT))
        user, how, source, also = found
        st.username = user["login"]
        url = user["html_url"]
        stats, p.projects = summarize(user, s.github.repos(st.username))
        p.github = stats.model_copy(update={"confirmed_by": how, "source_url": source, "also": also})
        p.github_url = url
        st.blog = user.get("blog") or None
        if user.get("location"):
            p.location = Sourced(value=user["location"], source_url=url)
        text = "\n".join(x for x in (user.get("bio"), user.get("blog"), s.github.profile_readme(st.username)) if x)
        st.found += [(u, url) for u in harvest_links(text)]
        st.contacts["github"] = (user.get("email"), None, json.dumps(user), url)

    def linkedin():
        source = li_source
        if not linkedin_pdf:
            if not c.linkedin_url:
                raise Skip("No LinkedIn profile found")
            if c.headline:
                p.headline = Sourced(value=c.headline, source_url=c.linkedin_url)
            return "Headline only. Upload the LinkedIn PDF for full history."
        text = pdf
        if not text:
            raise Skip("Couldn't read text from the uploaded PDF")
        facts = s.llm.extract_linkedin(text)
        p.experience = [Experience(**e.model_dump(), source_url=source) for e in facts.experience]
        p.education = [Education(**e.model_dump(), source_url=source) for e in facts.education]
        if facts.headline:
            p.headline = Sourced(value=facts.headline, source_url=source)
        if facts.location:
            p.location = Sourced(value=facts.location, source_url=source)
        _add_skills(p, facts.skills, source)
        st.website = facts.website
        st.found += [(u, source) for u in harvest_links(text)]
        st.contacts["linkedin"] = (facts.email, facts.phone, text, source)

    def portfolio():
        url = next(filter(None, map(_portfolio_url, (req.portfolio_url, c.portfolio_url, st.blog, st.website))), None)
        if not url:
            raise Skip("No portfolio found")
        p.portfolio_url = url
        text = page(url)
        if not text:
            raise Skip("Portfolio couldn't be read; shown as a link")
        facts = s.llm.extract_portfolio(text)
        if facts.headline and not p.headline:
            p.headline = Sourced(value=facts.headline, source_url=url)
        _add_skills(p, facts.skills, url)
        st.found += [(u, url) for u in harvest_links(text)]
        st.contacts["portfolio"] = (facts.email, facts.phone, text, url)

    def links():
        found: dict[str, OtherLink] = {}
        for url, source in st.found:
            name = platform_of(url)
            if name and name not in found:
                found[name] = OtherLink(platform=name, url=url, confirmed_by="self-linked", source_url=source)
        p.other_links = list(found.values())
        clues = PersonClues(
            name=c.name, company=req.company, city=req.city or c.location, github_username=st.username,
            portfolio_host=host_of(p.portfolio_url) if p.portfolio_url else None,
        )
        query = " ".join(x for x in (c.name, req.company, req.city) if x)
        for hit in s.exa.on_domains(query, list(ALLOWED_PLATFORMS)):
            name = platform_of(hit.url)
            if name and name not in found and search_hit_matches(clues, hit.title, hit.text):
                found[name] = OtherLink(platform=name, url=normalize_url(hit.url), confirmed_by="search-match", source_url=hit.url)
        p.other_links = list(found.values())

    def summary():
        p.summary, analysis = s.llm.write_summary(p)
        if not (p.projects or p.experience or p.skills):
            return THIN_DATA
        p.analysis = analysis

    def run(key: StepKey, fn) -> None:
        on_step(Step(key=key, label=STEP_LABELS[key], state="running"))
        state, note = "done", None
        try:
            note = fn()
        except Skip as e:
            state, note = "skipped", str(e)
        except SourceLimitError as e:
            state, note = "skipped", f"{e.service} free limit reached"
        except SourceUnavailable as e:
            state, note = "skipped", f"{e.service} unavailable right now"
        if note:
            p.notes.append(note)
        on_step(Step(key=key, label=STEP_LABELS[key], state=state, note=note))

    run("github", github)
    run("linkedin", linkedin)
    run("portfolio", portfolio)
    run("links", links)
    for email, phone, text, source in (st.contacts[k] for k in ("linkedin", "portfolio", "github") if k in st.contacts):
        if not p.email and (v := verbatim_or_none(email, text)):
            p.email = Sourced(value=v, source_url=source)
        if not p.phone and (v := verbatim_or_none(phone, text)):
            p.phone = Sourced(value=v, source_url=source)
    run("summary", summary)
    urls = _collect_sources(p.model_dump()) | {p.linkedin_url, p.github_url, p.portfolio_url}
    p.sources = sorted(u for u in urls if u and u.startswith("http"))
    return p
