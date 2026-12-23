import pytest

from app.models import Education, LookupRequest, PossibleLinkedIn, Profile
from app.pipeline import add_linkedin, build_profile
from app.sources.errors import SourceUnavailable
from app.sources.exa import SearchHit
from tests.test_pipeline import ADA, FakeExa, FakeGitHub, FakeLLM, gh_user, sources

SRI = "https://linkedin.com/in/sridevi-k"
SRI_HIT = SearchHit(SRI, "Sridevi K - Engineer - Zoho | LinkedIn", "Chennai. Engineer at Zoho.",
                    education=[Education(school="CIT", source_url=SRI)], photo="https://media.licdn.com/sri.jpg")
OTHER = SearchHit("https://linkedin.com/in/priya", "Priya S - LinkedIn", "Chennai")
GITHUB_ONLY = ADA.model_copy(update={"name": "Sridevi K", "linkedin_url": None, "github_url": "https://github.com/sri14", "from_link": True})


class ReadingExa(FakeExa):
    def contents(self, url):
        return SRI_HIT if url == SRI else None


def build(card=GITHUB_ONLY, exa=None):
    gh = FakeGitHub(users={"sri14": gh_user("sri14", name="Sridevi K")}, social={}, found=[])
    req = LookupRequest(github_url="https://github.com/sri14", city="Chennai")
    return build_profile(card, req, None, sources(exa=exa or FakeExa(people=[SRI_HIT, OTHER]), github=gh), lambda st: None)


def test_profile_without_linkedin_lists_possible_linkedins_by_name():
    p = build()
    assert [(x.url, x.name) for x in p.possible_linkedin] == [(SRI, "Sridevi K")]
    assert "name" in p.possible_linkedin[0].clues and "city" in p.possible_linkedin[0].clues


def test_profile_with_linkedin_has_no_possible_linkedin():
    assert build(card=GITHUB_ONLY.model_copy(update={"linkedin_url": SRI})).possible_linkedin == []


def test_possible_linkedin_search_failure_is_quiet():
    assert build(exa=FakeExa(error=SourceUnavailable("Exa", "down"))).possible_linkedin == []


def test_add_linkedin_joins_it_and_keeps_github():
    before = build()
    p = add_linkedin(before, SRI, sources(exa=ReadingExa(), llm=FakeLLM()), lambda st: None)
    assert (p.linkedin_url, p.linkedin_via) == (SRI, "Verified")
    assert p.education[0].school == "CIT" and p.possible_linkedin == []
    assert p.github.username == before.github.username


def test_add_linkedin_unreadable_raises():
    with pytest.raises(SourceUnavailable):
        add_linkedin(build(), SRI, sources(exa=FakeExa(), llm=FakeLLM()), lambda st: None)


def test_old_profiles_load_without_possible_linkedin():
    assert Profile.model_validate({"name": "Ada"}).possible_linkedin == []
    assert PossibleLinkedIn(url=SRI, name="Sridevi K", clues=["name"]).headline is None
