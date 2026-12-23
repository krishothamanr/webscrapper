import pytest

from app.jobs import JobStore
from app.models import Education, Experience, LookupRequest, OtherLink, Profile, Sourced
from app.pipeline import CONFIRM_STEPS, add_github, github_conflict
from app.sources.errors import SourceUnavailable
from tests.test_pipeline import ADA, FakeGitHub, FakeLLM, NOGH, REQ, gh_user, run, sources

LI = "https://linkedin.com/in/ada"
LINKEDIN_ONLY = run(NOGH, REQ, sources(github=FakeGitHub(user=None, found=[])))[0]


def add(profile, github, req=REQ, pages=None, llm=None):
    steps = []
    return add_github(profile, "adax", req, sources(github=github, pages=pages, llm=llm), steps.append), steps


def test_jobstore_start_with_keys():
    store = JobStore()
    job_id = store.start(lambda on_step: LINKEDIN_ONLY, "me", CONFIRM_STEPS)
    assert [s.key for s in store.jobs[job_id].steps] == ["github", "portfolio", "links", "summary"]


def test_add_github_adds_stats_projects_and_rewrites_summary():
    before = LINKEDIN_ONLY.model_copy(update={"possible_github": [], "summary": "Old."})
    p, steps = add(before, FakeGitHub(users={"adax": gh_user("adax", blog="")}, social={}))
    assert p.github.username == "adax" and p.github.confirmed_by == "verified" and p.github.source_url == "https://github.com/adax"
    assert p.github_url == "https://github.com/adax" and p.projects and p.possible_github == []
    assert p.summary == "Summary."
    assert [s.key for s in steps if s.state != "running"] == CONFIRM_STEPS
    assert not any(n.startswith("No GitHub account found") for n in p.notes)


def test_add_github_keeps_pdf_facts_and_request_none():
    src = "uploaded PDF"
    before = Profile(
        name="Ada Lovelace", linkedin_url=LI, location=Sourced(value="Pune", source_url=src),
        email=Sourced(value="ada@pdf.dev", source_url=src),
        experience=[Experience(title="SE", company="Infosys", source_url=src)],
        education=[Education(school="Anna University", source_url=src)],
        skills=[Sourced(value="Go", source_url=src)],
    )
    p, _ = add(before, FakeGitHub(users={"adax": gh_user("adax", location="Chennai", email="x@gh.dev", blog="")}, social={}), req=None)
    assert p.experience == before.experience and p.education == before.education
    assert p.email.value == "ada@pdf.dev" and p.location.value == "Pune"
    assert any(s.value == "Go" for s in p.skills)


def test_add_github_keeps_existing_portfolio():
    before = LINKEDIN_ONLY.model_copy(update={"portfolio_url": "https://ada.dev"})
    pages = {"https://blog.adax.dev": "should not be read"}
    p, _ = add(before, FakeGitHub(users={"adax": gh_user("adax", blog="https://blog.adax.dev")}, social={}), pages=pages)
    assert p.portfolio_url == "https://ada.dev"


def test_add_github_uses_blog_when_no_portfolio():
    p, _ = add(LINKEDIN_ONLY, FakeGitHub(users={"adax": gh_user("adax", blog="https://blog.adax.dev")}, social={}),
               pages={"https://blog.adax.dev": "Ada's blog"})
    assert p.portfolio_url == "https://blog.adax.dev"


def test_add_github_merges_other_links():
    leet = OtherLink(platform="LeetCode", url="https://leetcode.com/u/ada", confirmed_by="self-linked", source_url=LI)
    before = LINKEDIN_ONLY.model_copy(update={"other_links": [leet]})
    user = gh_user("adax", blog="", bio="https://kaggle.com/adax https://leetcode.com/u/ada")
    p, _ = add(before, FakeGitHub(users={"adax": user}, social={}))
    assert sorted(l.platform for l in p.other_links) == ["Kaggle", "LeetCode"]
    assert next(l for l in p.other_links if l.platform == "LeetCode") == leet


def test_add_github_source_down_raises():
    with pytest.raises(SourceUnavailable):
        add(LINKEDIN_ONLY, FakeGitHub(error=SourceUnavailable("GitHub", "down")))


def test_github_conflict():
    p = LINKEDIN_ONLY
    other = sources(github=FakeGitHub(users={"adax": gh_user("adax")}, social={"adax": ["https://www.linkedin.com/in/other"]}))
    assert github_conflict(p, "adax", other) == "https://linkedin.com/in/other"
    same = sources(github=FakeGitHub(users={"adax": gh_user("adax")}, social={"adax": ["https://linkedin.com/in/ada"]}))
    assert github_conflict(p, "adax", same) is None
    none = sources(github=FakeGitHub(users={"adax": gh_user("adax")}, social={}))
    assert github_conflict(p, "adax", none) is None


def test_add_github_works_for_a_one_letter_name():
    before = LINKEDIN_ONLY.model_copy(update={"name": "A", "possible_github": []})
    p, _ = add(before, FakeGitHub(users={"adax": gh_user("adax", blog="")}, social={}), req=None)
    assert p.github.username == "adax"


def test_add_github_ignores_a_portfolio_typed_for_someone_else():
    before = LINKEDIN_ONLY.model_copy(update={"possible_github": [], "portfolio_url": None})
    p, _ = add(before, FakeGitHub(users={"adax": gh_user("adax", blog="")}, social={}), req=REQ.model_copy(update={"portfolio_url": "https://stranger.dev"}))
    assert p.portfolio_url != "https://stranger.dev"
