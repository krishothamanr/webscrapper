import re
from typing import TYPE_CHECKING

from app.links import ALLOWED_PLATFORMS, host_of, linkedin_slug, normalize_url, platform_of
from app.models import Candidate, safe_photo
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import SearchHit

if TYPE_CHECKING:
    from app.pipeline import Sources

PROFILE_HOSTS = {"github.com", *ALLOWED_PLATFORMS}


def _is_profile_page(url: str) -> bool:
    return bool(linkedin_slug(url) or platform_of(url) or host_of(url) == "github.com")


def _name_from_title(title: str) -> str:
    return re.split(r"\s+[-|–]\s+", title, maxsplit=1)[0].strip()


def email_matches(email: str, s: "Sources") -> tuple[list[Candidate], list[SearchHit]]:
    """People found by the exact email: GitHub (profile or commit email) and profile pages that show it.
    Other pages that show the email come back as plain hits for the normal grouping."""
    cards: list[Candidate] = []
    try:
        logins = s.github.logins_by_email(email)
    except (SourceLimitError, SourceUnavailable):
        logins = []
    for login in logins[:3]:
        try:
            user = s.github.user(login)
        except (SourceLimitError, SourceUnavailable):
            break
        if user:
            cards.append(Candidate(
                id=f"e{len(cards) + 1}", name=user.get("name") or user["login"], location=user.get("location"),
                github_url=user["html_url"], why="Same email on GitHub", email_match=True, photo_url=safe_photo(user.get("avatar_url")),
            ))
    plain: list[SearchHit] = []
    try:
        hits = s.google.search(f'"{email}"') if s.google else []
    except (SourceLimitError, SourceUnavailable):
        hits = []
    for h in hits:
        if not re.search(rf"(?<![\w.+-]){re.escape(email)}(?![\w-])", f"{h.title} {h.text}".casefold()):
            continue
        if not _is_profile_page(h.url):
            plain.append(h)
            continue
        url = normalize_url(h.url)
        field = "linkedin_url" if linkedin_slug(url) else "github_url" if host_of(url) == "github.com" else "portfolio_url"
        cards.append(Candidate(
            id=f"e{len(cards) + 1}", name=_name_from_title(h.title) or email.split("@")[0], why="Same email on their profile page",
            email_match=True, **{field: h.url if field == "linkedin_url" else url},
        ))
    return cards, plain
