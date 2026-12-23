import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

ALLOWED_PLATFORMS: dict[str, str] = {
    "leetcode.com": "LeetCode",
    "hackerrank.com": "HackerRank",
    "codeforces.com": "Codeforces",
    "codechef.com": "CodeChef",
    "kaggle.com": "Kaggle",
    "stackoverflow.com": "Stack Overflow",
}

URL_RE = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
GITHUB_RE = re.compile(r"(?<![\w.-])(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9-]{1,39})(?![\w-])", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PERSONAL_MAIL = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com", "live.com",
    "icloud.com", "proton.me", "protonmail.com", "rediffmail.com",
})
LINKEDIN_RE = re.compile(r"linkedin\.com/in/([\w%-]+)", re.I)
GITHUB_RESERVED = {"about", "features", "orgs", "pricing", "settings", "sponsors", "topics", "marketplace", "login", "join"}


def normalize_url(url: str) -> str:
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    host = parts.netloc.lower().removeprefix("www.")
    return f"{parts.scheme.lower()}://{host}{parts.path}".rstrip("/")


def host_of(url: str) -> str:
    return urlsplit(normalize_url(url)).hostname or ""


def platform_of(url: str) -> str | None:
    host = host_of(url)
    return next((name for domain, name in ALLOWED_PLATFORMS.items() if host == domain or host.endswith("." + domain)), None)


def harvest_links(text: str) -> list[str]:
    found = (normalize_url(m.rstrip(".,;:!?")) for m in URL_RE.findall(text))
    return list(dict.fromkeys(found))


def github_logins(text: str) -> list[str]:
    found = {}
    for login in GITHUB_RE.findall(text):
        if login.casefold() not in GITHUB_RESERVED:
            found.setdefault(login.casefold(), login)
    return list(found.values())


def linkedin_slug(url: str | None) -> str | None:
    m = LINKEDIN_RE.search(url or "")
    return m.group(1).casefold() if m else None


def linkedin_slugs(text: str) -> set[str]:
    return {s.casefold() for s in LINKEDIN_RE.findall(text)}


def pages_login(url: str | None) -> str | None:
    host = host_of(url) if url else ""
    return host.removesuffix(".github.io") if host.endswith(".github.io") else None


def normalize_name(name: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c))
    return " ".join(plain.replace(".", "").split())


SHORT_FORMS = {
    "govt": "government", "gov": "government", "engg": "engineering", "engineeering": "engineering", "univ": "university",
    "inst": "institute", "clg": "college", "coll": "college", "tech": "technology", "&": "and",
}
ACRONYM_SKIP = {"of", "and", "the", "for", "in", "at", "&"}


def _org_words(text: str) -> list[str]:
    return [SHORT_FORMS.get(w, w) for w in re.findall(r"\w+|&", normalize_name(text))]


def org_mentioned(org: str, text: str) -> bool:
    """Whether `text` names the organisation `org`, allowing short forms (Govt, Engg) and acronyms (CIT)."""
    want = _org_words(org)
    if not want:
        return False
    have = _org_words(text)
    if f" {' '.join(want)} " in f" {' '.join(have)} ":
        return True
    words = [w for w in re.findall(r"[^\W\d_]+", text) if w.casefold() not in ACRONYM_SKIP]

    def acronym_in_text(a: str) -> bool:
        n = len(a)
        return 2 <= n <= 6 and any(
            all(w[0].isupper() for w in words[i:i + n]) and "".join(w[0] for w in words[i:i + n]).casefold() == a
            for i in range(len(words) - n + 1)
        )

    # "CIT" or "CIT Chennai": one word is an acronym, every other word appears as is.
    return any(acronym_in_text(a) and all(w in have for w in want if w != a) for a in want)


@dataclass
class PersonClues:
    name: str
    company: str | None
    city: str | None
    github_username: str | None
    portfolio_host: str | None


def search_hit_matches(clues: PersonClues, title: str, text: str) -> bool:
    hay = normalize_name(f"{title} {text}")
    words = set(re.findall(r"\w+", hay))
    tokens = re.findall(r"\w+", normalize_name(clues.name))
    if not tokens or not all(t in words if len(t) > 1 else any(w.startswith(t) for w in words) for t in tokens):
        return False
    city = clues.city.split(",")[0] if clues.city else None
    hints = [normalize_name(c) for c in (city, clues.github_username, clues.portfolio_host) if c]
    return any(h and h in hay for h in hints) or bool(clues.company and org_mentioned(clues.company, f"{title} {text}"))
