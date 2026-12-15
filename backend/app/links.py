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


def normalize_name(name: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c))
    return " ".join(plain.replace(".", "").split())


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
    hints = [normalize_name(c) for c in (clues.company, clues.city, clues.github_username, clues.portfolio_host) if c]
    return any(h and h in hay for h in hints)
