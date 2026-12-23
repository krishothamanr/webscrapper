import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.links import (
    ALLOWED_PLATFORMS, EMAIL_RE, PersonClues, github_logins, harvest_links, host_of, linkedin_slug, normalize_name,
    normalize_url, org_mentioned, pages_login, platform_of, search_hit_matches,
)
from app.llm import LLM, extras_that_fit, keep_known_urls, verbatim_or_none
from app.models import (
    STEP_LABELS, Candidate, Education, Experience, LookupRequest, OtherLink, PossibleGitHub, Profile, Sourced, Step, StepKey, safe_photo,
)
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import ExaClient, SearchHit
from app.sources.github import GitHubClient, summarize, username_from_url
from app.email_search import email_matches
from app.link_search import linked_candidate, linkedin_mentioning, possible_linkedins, user_links
from app.sources.google import GoogleClient
from app.sources.linkedin_pdf import pdf_text

NOT_PORTFOLIO = {"linkedin.com", "github.com", *ALLOWED_PLATFORMS}
PDF_AGAIN = "Search again with their resume or LinkedIn PDF attached"
THIN_DATA = f"Not enough data to judge strengths and gaps. {PDF_AGAIN}."
DOC_NAME = "Uploaded PDF"
NO_GITHUB = "No GitHub account found"
PDF_HINT = f". {PDF_AGAIN} to check for a linked GitHub."
EMAIL_CLUE = "same email as their own pages"
GITHUB_LOGIN_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?", re.I)
NOT_LINKED = "GitHub account with a similar name. Nothing links it to a LinkedIn profile."


@dataclass
class Sources:
    exa: ExaClient
    github: GitHubClient
    read_page: Callable[[str], str | None]
    llm: LLM
    google: GoogleClient | None = None


class NoEmailMatch(LookupError):
    pass


def find_candidates(req: LookupRequest, s: Sources) -> list[Candidate]:
    linked = linked_candidate(req, s) if (req.github_url or req.linkedin_url or req.portfolio_url) else None
    first = [linked] if linked else []
    matched, plain = email_matches(req.email, s) if req.email else ([], [])
    first = _first_wins(first + matched)
    name = req.name or (linked.name if linked else None)
    if not name:
        if req.email and not matched:
            raise NoEmailMatch(req.email)
        return first
    if name != req.name:
        req = req.model_copy(update={"name": name})
    query = " ".join(x for x in (req.name, req.role, req.company, req.city) if x)
    fetches = [lambda: s.exa.people(query), lambda: s.github.search_users(req.name)]
    if s.google:
        fetches.append(lambda: s.google.search(" ".join(x for x in (req.name, req.company, req.city) if x)))
    results, errors = [], []
    for fetch in fetches:
        try:
            results.append(fetch())
        except (SourceLimitError, SourceUnavailable) as e:
            results.append([])
            errors.append(e)
    if len(errors) == len(fetches):
        raise errors[0]
    hits, users = results[0], results[1]
    if s.google:
        hits = _merge_hits(hits, results[2])
    hits = _merge_hits(hits, extras_that_fit(req, hits, users, plain))
    if linked and linked.github_url and not linked.linkedin_url:
        first = [linkedin_mentioning(first[0], hits)] + first[1:]
    if not hits and not users:
        return first
    known = {h.url for h in hits} | {u["html_url"] for u in users} | {u["blog"] for u in users if u.get("blog")}
    texts = {normalize_url(h.url): h.text for h in hits}
    grouped = _with_history(_unpair_lookalikes(keep_known_urls(s.llm.group_candidates(req, hits, users), known), texts, users), hits, users)
    return _first_wins(first + [
        c.model_copy(update={"linkedin_github": _first_github(texts.get(normalize_url(c.linkedin_url)) if c.linkedin_url else None),
                             "email_match": False, "from_link": False, "linkedin_via": None})
        for c in grouped
    ])


def _first_wins(cands: list[Candidate]) -> list[Candidate]:
    """Drop later cards for a person already shown: same LinkedIn, GitHub or portfolio link."""
    seen: set[str] = set()
    out = []
    for c in cands:
        urls = {normalize_url(u) for u in (c.linkedin_url, c.github_url, c.portfolio_url) if u}
        if urls & seen:
            continue
        seen |= urls
        out.append(c)
    return out


def _with_history(cands: list[Candidate], hits: list[SearchHit], users: list[dict]) -> list[Candidate]:
    """Copy LinkedIn history and a photo from the search data onto each candidate (the LLM never sets these)."""
    by_url = {normalize_url(h.url): h for h in hits}
    avatars = {normalize_url(u["html_url"]): u.get("avatar_url") for u in users if u.get("html_url")}
    out = []
    for c in cands:
        hit = by_url.get(normalize_url(c.linkedin_url)) if c.linkedin_url else None
        avatar = avatars.get(normalize_url(c.github_url)) if c.github_url else None
        out.append(c.model_copy(update={
            "experience": hit.experience if hit else [],
            "education": hit.education if hit else [],
            "photo_url": safe_photo((hit and hit.photo) or avatar),
        }))
    return out


def _merge_hits(first: list[SearchHit], more: list[SearchHit]) -> list[SearchHit]:
    seen = {normalize_url(h.url) for h in first}
    return first + [h for h in more if normalize_url(h.url) not in seen]


def _unpair_lookalikes(cands: list[Candidate], texts: dict[str, str], users: list[dict]) -> list[Candidate]:
    by_url = {normalize_url(u["html_url"]): u for u in users}
    solo = {normalize_url(c.github_url) for c in cands if c.github_url and not (c.linkedin_url or c.portfolio_url)}
    out, extra = [], []
    for c in cands:
        web = [normalize_url(u) for u in (c.linkedin_url, c.portfolio_url) if u]
        if not (c.github_url and web):
            out.append(c)
            continue
        g = normalize_url(c.github_url)
        login = g.rsplit("/", 1)[-1].casefold()
        in_text = any(login in {x.casefold() for x in github_logins(texts.get(w, ""))} for w in web)
        user = by_url.get(g)
        urls, slugs = user_links(user) if user else (set(), set())
        if in_text or set(web) & urls or (linkedin_slug(c.linkedin_url) or "") in slugs:
            out.append(c)
            continue
        out.append(c.model_copy(update={"github_url": None}))
        if user and g not in solo:
            solo.add(g)
            extra.append(Candidate(
                id=f"gh-{user['login']}", name=user.get("name") or user["login"], location=user.get("location"),
                github_url=user["html_url"], why=NOT_LINKED,
            ))
    return out + extra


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


def _clues(user: dict, c: Candidate, req: LookupRequest) -> list[str]:
    words = set(re.findall(r"\w+", normalize_name(f"{user.get('name') or ''} {user['login']}")))
    about = " ".join(x for x in (user.get("company"), user.get("bio")) if x)
    city = (req.city or c.location or "").split(",")[0]
    found = []
    if (tokens := re.findall(r"\w+", normalize_name(c.name))) and all(t in words for t in tokens if len(t) > 1):
        found.append("name")
    if city and normalize_name(city) in normalize_name(user.get("location") or ""):
        found.append("city")
    if req.company and org_mentioned(req.company, about):
        found.append("company")
    return found


GitHubFind = tuple[dict, str, str, list[str]]


def _pick(accounts: list[tuple[dict, str, str]]) -> GitHubFind:
    accounts.sort(key=lambda a: -a[0].get("public_repos", 0))
    (user, how, source), rest = accounts[0], accounts[1:]
    return user, how, source, [u["html_url"] for u, _, _ in rest]


SEARCHED_CLUE = "the GitHub you searched with"


def _find_github(c: Candidate, req: LookupRequest, trusted: list[tuple[str, str]], s: Sources,
                 searched: str | None = None) -> tuple[GitHubFind | None, list[PossibleGitHub]]:
    """`searched` is a GitHub login typed with the search for a different card: a strong lead, joined only with proof."""
    gh = s.github
    if req.github_url and (login := username_from_url(req.github_url)) and (user := gh.user(login)):
        return (user, "you-provided", req.github_url, []), []
    mine = {normalize_url(u) for u in (req.portfolio_url, c.portfolio_url, req.linkedin_url, c.linkedin_url) if u}
    slug = linkedin_slug(req.linkedin_url or c.linkedin_url)

    linked = {}
    for text, source in trusted:
        for login in github_logins(text):
            linked.setdefault(login.casefold(), (login, source))
    for url in (req.portfolio_url, c.portfolio_url):
        if login := pages_login(url):
            linked.setdefault(login.casefold(), (login, normalize_url(url)))
    accounts = [(user, "self-linked", source) for login, source in list(linked.values())[:3] if (user := gh.user(login))]
    if accounts:
        return _pick(accounts), []

    emails = {e.casefold() for text, _ in trusted for e in EMAIL_RE.findall(text)} | ({req.email} if req.email else set())
    leads: dict[str, list[str]] = {}
    cache: dict[str, dict] = {}

    def lead(login: str, clue: str | None = None) -> None:
        if GITHUB_LOGIN_RE.fullmatch(login):
            clues = leads.setdefault(login.casefold(), [])
            if clue and clue not in clues:
                clues.append(clue)

    if searched:
        lead(searched, SEARCHED_CLUE)
    on_linkedin = {x.casefold() for x in github_logins(c.linkedin_github or "")}
    for login in github_logins(c.linkedin_github or ""):
        lead(login, "linked on their LinkedIn page")
    for e in sorted(emails)[:2]:
        try:
            for login in gh.logins_by_email(e):
                lead(login, EMAIL_CLUE)
        except SourceUnavailable:
            pass
    if slug:
        for guess in (slug, re.sub(r"[^a-z]", "", slug)):
            lead(guess, "same username as their LinkedIn")
        try:
            hits = s.exa.on_domains(f"linkedin.com/in/{slug}", ["github.com"])
        except (SourceLimitError, SourceUnavailable):
            hits = []
        for h in hits:
            if slug in h.text.casefold():
                for login in github_logins(h.url)[:1]:
                    lead(login, "a GitHub page mentions their LinkedIn")
    if login := username_from_url(c.github_url or ""):
        lead(login)
    for user in gh.search_users(c.name) if c.name != DOC_NAME else []:
        cache[user["login"].casefold()] = user
        lead(user["login"])

    confirmed, possible = [], []
    for key, origin in list(leads.items())[:10]:
        if not (user := cache.get(key) or gh.user(key)):
            continue
        urls, slugs = user_links(user, gh)
        email = (user.get("email") or "").casefold()
        if mine & urls or (slug and slug in slugs):
            confirmed.append((user, "links-back", user["html_url"]))
        elif searched and key == searched.casefold() and key in on_linkedin:
            confirmed.append((user, "self-linked", c.linkedin_url))
        elif EMAIL_CLUE in origin or (email and email in emails):
            confirmed.append((user, "same-email", user["html_url"]))
        elif not (slug and slugs - {slug}) and user.get("public_repos", 0) > 0 and (clues := _clues(user, c, req) + origin):
            possible.append(PossibleGitHub(
                username=user["login"], url=user["html_url"], public_repos=user.get("public_repos", 0),
                updated_at=user.get("updated_at"), clues=clues,
            ))
    if confirmed:
        return _pick(confirmed), []
    possible.sort(key=lambda g: (SEARCHED_CLUE not in g.clues, -len(g.clues), -g.public_repos))
    return None, possible[:3]


def _collect_sources(value) -> set[str]:
    if isinstance(value, dict):
        return {u for k, v in value.items() for u in ({v} if k == "source_url" and isinstance(v, str) else _collect_sources(v))}
    if isinstance(value, list):
        return {u for v in value for u in _collect_sources(v)}
    return set()


def candidate_from_document(text: str) -> tuple[Candidate, LookupRequest]:
    linkedin = f"https://linkedin.com/in/{slug}" if (slug := linkedin_slug(text)) else None
    c = Candidate(id="document", name=DOC_NAME, linkedin_url=linkedin, why="From the uploaded PDF", pinned=True)
    return c, LookupRequest(name=DOC_NAME, linkedin_url=linkedin)


class _Build:
    """One profile build. Each method is a step; build_profile and add_github run them in their own order."""

    def __init__(self, p: Profile, c: Candidate, req: LookupRequest, s: Sources, on_step: Callable[[Step], None],
                 linkedin_pdf: bytes | None = None, from_document: bool = False, confirmed: dict | None = None):
        self.p, self.c, self.req, self.s, self.on_step = p, c, req, s, on_step
        self.searched: str | None = None
        self.linkedin_pdf, self.from_document, self.confirmed = linkedin_pdf, from_document, confirmed
        self.st = _State()
        self.li_source = c.linkedin_url or "uploaded PDF"
        self.pdf = pdf_text(linkedin_pdf) if linkedin_pdf else None

    def page(self, url: str) -> str | None:
        if url not in self.st.pages:
            self.st.pages[url] = self.s.read_page(url)
        return self.st.pages[url]

    def github(self):
        p, st, c, req, s = self.p, self.st, self.c, self.req, self.s
        if self.confirmed:
            user = self.confirmed
            how, source, also = "verified", user["html_url"], []
            p.possible_github = []
        else:
            trusted = [(self.pdf, self.li_source)] if self.pdf else []
            for url in dict.fromkeys(filter(None, map(_portfolio_url, (req.portfolio_url, c.portfolio_url, st.website)))):
                if text := self.page(url):
                    trusted.append((text, url))
            found, p.possible_github = _find_github(c.model_copy(update={"name": p.name}), req, trusted, s, self.searched)
            if not found:
                raise Skip(NO_GITHUB + ("" if self.linkedin_pdf else PDF_HINT))
            user, how, source, also = found
        st.username = user["login"]
        url = user["html_url"]
        stats, p.projects = summarize(user, s.github.repos(st.username))
        p.github = stats.model_copy(update={"confirmed_by": how, "source_url": source, "also": also})
        p.github_url = url
        p.photo_url = p.photo_url or safe_photo(user.get("avatar_url"))
        st.blog = user.get("blog") or None
        if user.get("location") and not (self.confirmed and p.location):
            p.location = Sourced(value=user["location"], source_url=url)
        text = "\n".join(x for x in (user.get("bio"), user.get("blog"), s.github.profile_readme(st.username)) if x)
        st.found += [(u, url) for u in harvest_links(text)]
        st.contacts["github"] = (user.get("email"), None, json.dumps(user), url)

    def linkedin(self):
        p, st, c, s = self.p, self.st, self.c, self.s
        source = self.li_source
        if not self.linkedin_pdf:
            if not c.linkedin_url:
                p.possible_linkedin = possible_linkedins(p, self.req, s)
                raise Skip("No LinkedIn profile found")
            if c.headline:
                p.headline = Sourced(value=c.headline, source_url=c.linkedin_url)
            if c.experience or c.education:
                p.experience, p.education = c.experience, c.education
                return f"Work and education from LinkedIn search data. {PDF_AGAIN} for skills and full details."
            return f"Headline only. {PDF_AGAIN} for full history."
        text = self.pdf
        if not text:
            raise Skip("Couldn't read text from the uploaded PDF")
        facts = s.llm.extract_linkedin(text)
        if self.from_document and facts.name:
            p.name = facts.name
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

    def portfolio(self):
        p, st, c, req, s = self.p, self.st, self.c, self.req, self.s
        if self.confirmed and p.portfolio_url:
            return None
        url = next(filter(None, map(_portfolio_url, (req.portfolio_url, c.portfolio_url, st.blog, st.website))), None)
        if not url:
            raise Skip("No portfolio found")
        p.portfolio_url = url
        text = self.page(url)
        if not text:
            raise Skip("Portfolio couldn't be read; shown as a link")
        facts = s.llm.extract_portfolio(text)
        if facts.headline and not p.headline:
            p.headline = Sourced(value=facts.headline, source_url=url)
        _add_skills(p, facts.skills, url)
        st.found += [(u, url) for u in harvest_links(text)]
        st.contacts["portfolio"] = (facts.email, facts.phone, text, url)

    def links(self):
        p, st, c, req, s = self.p, self.st, self.c, self.req, self.s
        found: dict[str, OtherLink] = {l.platform: l for l in p.other_links} if self.confirmed else {}
        for url, source in st.found:
            name = platform_of(url)
            if name and name not in found:
                found[name] = OtherLink(platform=name, url=url, confirmed_by="self-linked", source_url=source)
        p.other_links = list(found.values())
        clues = PersonClues(
            name=p.name, company=req.company, city=req.city or c.location, github_username=st.username,
            portfolio_host=host_of(p.portfolio_url) if p.portfolio_url else None,
        )
        if p.name == DOC_NAME:
            raise Skip("Couldn't find their name in the PDF")
        query = " ".join(x for x in (p.name, req.company, req.city) if x)
        for hit in s.exa.on_domains(query, list(ALLOWED_PLATFORMS)):
            name = platform_of(hit.url)
            if name and name not in found and search_hit_matches(clues, hit.title, hit.text):
                found[name] = OtherLink(platform=name, url=normalize_url(hit.url), confirmed_by="search-match", source_url=hit.url)
        p.other_links = list(found.values())

    def summary(self):
        p = self.p
        p.summary, analysis = self.s.llm.write_summary(p)
        if not (p.projects or p.experience or p.skills):
            return THIN_DATA
        p.analysis = analysis

    def run(self, key: StepKey, fn, strict: bool = False) -> None:
        self.on_step(Step(key=key, label=STEP_LABELS[key], state="running"))
        state, note = "done", None
        try:
            note = fn()
        except Skip as e:
            state, note = "skipped", str(e)
        except SourceLimitError as e:
            if strict:
                raise
            state, note = "skipped", f"{e.service} free limit reached"
        except SourceUnavailable as e:
            if strict:
                raise
            state, note = "skipped", f"{e.service} unavailable right now"
        if note and note not in self.p.notes:
            self.p.notes.append(note)
        self.on_step(Step(key=key, label=STEP_LABELS[key], state=state, note=note))

    def fill_contacts(self):
        p, st = self.p, self.st
        for email, phone, text, source in (st.contacts[k] for k in ("linkedin", "portfolio", "github") if k in st.contacts):
            if not p.email and (v := verbatim_or_none(email, text)):
                p.email = Sourced(value=v, source_url=source)
            if not p.phone and (v := verbatim_or_none(phone, text)):
                p.phone = Sourced(value=v, source_url=source)

    def finish(self) -> Profile:
        p = self.p
        urls = _collect_sources(p.model_dump()) | {p.linkedin_url, p.github_url, p.portfolio_url}
        p.sources = sorted(u for u in urls if u and u.startswith("http"))
        return p


def _own_links(req: LookupRequest, c: Candidate) -> LookupRequest:
    """Links typed with the search belong to the "From your link" card; other cards keep only links they already have."""
    if c.from_link:
        return req
    return req.model_copy(update={
        f: None for f in ("github_url", "linkedin_url", "portfolio_url")
        if getattr(req, f) and normalize_url(getattr(req, f)) != normalize_url(getattr(c, f) or "")
    })


def build_profile(
    c: Candidate, req: LookupRequest, linkedin_pdf: bytes | None, s: Sources, on_step: Callable[[Step], None],
    from_document: bool = False,
) -> Profile:
    typed_github = req.github_url
    req = _own_links(req, c)
    via = ("From the uploaded PDF" if from_document else c.linkedin_via or ("From your link" if c.from_link and req.linkedin_url else None)
           or ("Found by search" if c.linkedin_url else None))
    p = Profile(name=c.name, linkedin_url=c.linkedin_url, linkedin_via=via, photo_url=c.photo_url, email_provided=req.email)
    b = _Build(p, c, req, s, on_step, linkedin_pdf, from_document)
    if typed_github and not req.github_url:
        b.searched = username_from_url(typed_github)
    for key, fn in ((("linkedin", b.linkedin), ("github", b.github)) if from_document else (("github", b.github), ("linkedin", b.linkedin))):
        b.run(key, fn)
    b.run("portfolio", b.portfolio)
    b.run("links", b.links)
    b.fill_contacts()
    b.run("summary", b.summary)
    return b.finish()


CONFIRM_STEPS: list[StepKey] = ["github", "portfolio", "links", "summary"]
STALE_NOTES = (NO_GITHUB, "GitHub ", THIN_DATA)


def github_conflict(profile: Profile, username: str, s: Sources) -> str | None:
    """The LinkedIn a GitHub account links to, when that is not this profile's LinkedIn."""
    mine = linkedin_slug(profile.linkedin_url)
    user = s.github.user(username)
    if not mine or not user:
        return None
    _, slugs = user_links(user, s.github)
    other = sorted(slug for slug in slugs if slug != mine.casefold())
    return f"https://linkedin.com/in/{other[0]}" if other and mine.casefold() not in slugs else None


def add_github(profile: Profile, username: str, req: LookupRequest | None, s: Sources, on_step: Callable[[Step], None]) -> Profile:
    """Add a GitHub the user confirmed to an existing profile, keeping every fact it already has, and rewrite the summary.
    A GitHub or LLM failure raises, so the caller saves nothing."""
    user = s.github.user(username)
    if not user:
        raise SourceUnavailable("GitHub", f"no user {username}")
    p = profile.model_copy(deep=True)
    p.notes = [n for n in p.notes if not n.startswith(STALE_NOTES) and not (n == "No portfolio found" and not p.portfolio_url)]
    c = Candidate.model_construct(id="confirm", name=p.name, location=p.location.value if p.location else None,
                                  linkedin_url=p.linkedin_url, github_url=None, portfolio_url=p.portfolio_url, why="",
                                  from_link=False, email_match=False, linkedin_via=None)
    req = _own_links(req, c) if req else LookupRequest.model_construct(name=p.name, linkedin_url=p.linkedin_url)
    b = _Build(p, c, req, s, on_step, confirmed=user)
    b.run("github", b.github, strict=True)
    b.run("portfolio", b.portfolio)
    b.run("links", b.links)
    b.fill_contacts()
    b.run("summary", b.summary, strict=True)
    return b.finish()


CONFIRM_LINKEDIN_STEPS: list[StepKey] = ["linkedin", "summary"]


def add_linkedin(profile: Profile, url: str, s: Sources, on_step: Callable[[Step], None]) -> Profile:
    """Add a LinkedIn the user confirmed to an existing profile, keeping every fact it has, and rewrite the summary.
    An unreadable LinkedIn or an LLM failure raises, so the caller saves nothing."""
    p = profile.model_copy(deep=True)
    pick = next((x for x in p.possible_linkedin if x.url == url), None)

    def read():
        hit = s.exa.contents(url)
        if not hit:
            raise SourceUnavailable("LinkedIn", f"couldn't read {url}")
        p.linkedin_url, p.linkedin_via, p.possible_linkedin = url, "Verified", []
        p.notes = [n for n in p.notes if n != "No LinkedIn profile found"]
        if pick and pick.headline and not p.headline:
            p.headline = Sourced(value=pick.headline, source_url=url)
        p.experience = p.experience or hit.experience
        p.education = p.education or hit.education
        p.photo_url = safe_photo(hit.photo) or p.photo_url
        if url not in p.sources:
            p.sources.append(url)

    c = Candidate.model_construct(id="confirm", name=p.name, why="", from_link=False, email_match=False, linkedin_via=None)
    b = _Build(p, c, LookupRequest.model_construct(name=p.name), s, on_step)
    b.run("linkedin", read, strict=True)
    b.run("summary", b.summary, strict=True)
    return b.finish()
