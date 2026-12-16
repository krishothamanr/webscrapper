import json
from pathlib import Path

import pytest
from fpdf import FPDF

from app.llm import EducationFact, ExperienceFact, LinkedInFacts, PortfolioFacts
from app.models import Candidate, LookupRequest
from app.pipeline import Sources, build_profile, find_candidates
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import SearchHit

FIX = Path(__file__).parent / "fixtures"
USER = json.loads((FIX / "github_user.json").read_text())
REPOS = json.loads((FIX / "github_repos.json").read_text())


def boom(*a, **k):
    raise AssertionError("should not be called")


class FakeExa:
    def __init__(self, people=(), domains=(), error=None):
        self._people, self._domains, self.error = list(people), list(domains), error

    def people(self, query, limit=10):
        if self.error:
            raise self.error
        return self._people

    def on_domains(self, query, domains, limit=10):
        if self.error:
            raise self.error
        return self._domains


class FakeGitHub:
    def __init__(self, user=USER, repos=REPOS, readme="", found=(), error=None):
        self._user, self._repos, self._readme, self._found, self.error = user, repos, readme, list(found), error

    def user(self, username):
        if self.error:
            raise self.error
        return self._user

    def repos(self, username):
        return self._repos

    def profile_readme(self, username):
        return self._readme

    def search_users(self, name, city, limit=5):
        if self.error:
            raise self.error
        return self._found


class FakeLLM:
    def __init__(self, groups=(), linkedin=None, portfolio=None):
        self.groups, self.linkedin, self.portfolio = list(groups), linkedin, portfolio

    def group_candidates(self, req, hits, users):
        return self.groups

    def extract_linkedin(self, text):
        return self.linkedin

    def extract_portfolio(self, text):
        return self.portfolio

    def write_summary(self, profile):
        return "Summary."


def sources(exa=None, github=None, pages=None, llm=None):
    pages = pages or {}
    return Sources(exa=exa or FakeExa(), github=github or FakeGitHub(), read_page=lambda url: pages.get(url), llm=llm or FakeLLM())


def make_pdf(text):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    pdf.multi_cell(0, 10, text)
    return bytes(pdf.output())


def run(c, req, s, pdf=None):
    steps = []
    return build_profile(c, req, pdf, s, steps.append), steps


ADA = Candidate(id="c1", name="Ada Lovelace", headline="SE at Infosys", location="Chennai", linkedin_url="https://linkedin.com/in/ada", github_url="https://github.com/ada", why="x")
REQ = LookupRequest(name="Ada Lovelace", company="Infosys", city="Chennai")


def test_find_candidates_pinned_skips_search():
    s = sources(exa=FakeExa(), github=FakeGitHub(), llm=FakeLLM())
    s.exa.people = boom
    s.llm.group_candidates = boom
    out = find_candidates(LookupRequest(name="Ada", github_url="https://github.com/ada", city="Pune"), s)
    assert len(out) == 1
    assert out[0].pinned and out[0].id == "c1" and out[0].why == "Link you provided"
    assert out[0].github_url == "https://github.com/ada"
    assert out[0].location == "Pune"


def test_find_candidates_empty():
    llm = FakeLLM()
    llm.group_candidates = boom
    assert find_candidates(REQ, sources(llm=llm)) == []


def test_find_candidates_drops_invented_urls():
    hit = SearchHit("https://linkedin.com/in/ada", "Ada Lovelace - Infosys", "Chennai")
    llm = FakeLLM(groups=[Candidate(id="z", name="Ada", linkedin_url="https://linkedin.com/in/ada", github_url="https://github.com/invented", why="w")])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[hit]), llm=llm))
    assert out[0].linkedin_url == "https://linkedin.com/in/ada"
    assert out[0].github_url is None


def test_find_candidates_survives_one_source_down():
    llm = FakeLLM(groups=[Candidate(id="z", name="Ada", github_url="https://github.com/ada", why="w")])
    out = find_candidates(REQ, sources(exa=FakeExa(error=SourceLimitError("Exa")), github=FakeGitHub(found=[USER]), llm=llm))
    assert out[0].github_url == "https://github.com/ada"


def test_find_candidates_all_sources_down_raises():
    with pytest.raises(SourceLimitError):
        find_candidates(REQ, sources(exa=FakeExa(error=SourceLimitError("Exa")), github=FakeGitHub(error=SourceUnavailable("GitHub", "x"))))


def test_build_profile_full():
    readme = "LeetCode https://leetcode.com/u/ada and https://x.com/ada"
    li = LinkedInFacts(
        headline="Software Engineer", location="Chennai", email="ada@x.dev", phone=None, website=None,
        experience=[ExperienceFact(title="SE", company="Infosys", start="2020", end=None, description=None)],
        education=[EducationFact(school="Anna University", degree="BE", start=None, end="2019")],
        skills=["Python"],
    )
    pf = PortfolioFacts(headline=None, email=None, phone=None, skills=["Go", "python"])
    exa = FakeExa(domains=[
        SearchHit("https://www.kaggle.com/ada", "Ada Lovelace | Kaggle", "Ada Lovelace, Chennai"),
        SearchHit("https://codeforces.com/profile/ada2", "Ada Smith", "Codeforces user"),
    ])
    s = sources(exa=exa, github=FakeGitHub(readme=readme), pages={"https://ada.dev": "Ada builds tools"}, llm=FakeLLM(linkedin=li, portfolio=pf))
    pdf = make_pdf("Experience Software Engineer at Infosys since 2020. Contact ada@x.dev")
    p, steps = run(ADA, REQ, s, pdf)

    assert [st.key for st in steps if st.state != "running"] == ["github", "linkedin", "portfolio", "links", "summary"]
    assert all(st.state == "done" for st in steps if st.state != "running")
    assert p.github.username == "ada" and len(p.projects) == 6
    assert p.headline.value == "Software Engineer"
    assert p.email.value == "ada@x.dev" and p.email.source_url == "https://linkedin.com/in/ada"
    assert p.experience[0].company == "Infosys" and p.experience[0].source_url == "https://linkedin.com/in/ada"
    assert p.education[0].school == "Anna University"
    assert [sk.value for sk in p.skills] == ["Python", "Go"]
    assert p.portfolio_url == "https://ada.dev"
    links = {(o.platform, o.confirmed_by, o.url) for o in p.other_links}
    assert links == {("LeetCode", "self-linked", "https://leetcode.com/u/ada"), ("Kaggle", "search-match", "https://kaggle.com/ada")}
    assert p.summary == "Summary."
    assert "https://github.com/ada" in p.sources and "https://ada.dev" in p.sources
    assert all(u.startswith("http") for u in p.sources)


def test_build_profile_minimal():
    c = Candidate(id="c1", name="Ada", why="x")
    p, steps = run(c, LookupRequest(name="Ada"), sources())
    assert p.github is None
    for note in ["No GitHub account found", "No LinkedIn profile found", "No portfolio found"]:
        assert note in p.notes
    assert p.summary == "Summary."
    assert steps[-1].key == "summary" and steps[-1].state == "done"


def test_build_profile_headline_only_without_pdf():
    p, steps = run(ADA, REQ, sources(github=FakeGitHub(user=None)))
    assert p.headline.value == "SE at Infosys" and p.headline.source_url == "https://linkedin.com/in/ada"
    assert "Headline only. Upload the LinkedIn PDF for full history." in p.notes


def test_build_profile_unreadable_pdf():
    p, steps = run(ADA, REQ, sources(), pdf=b"not a pdf")
    assert "Couldn't read text from the uploaded PDF" in p.notes
    assert p.summary == "Summary."


def test_build_profile_survives_limits():
    s = sources(exa=FakeExa(error=SourceLimitError("Exa")), github=FakeGitHub(error=SourceLimitError("GitHub")))
    p, steps = run(ADA, REQ, s)
    final = {st.key: st for st in steps if st.state != "running"}
    assert final["github"].state == "skipped" and final["github"].note == "GitHub free limit reached"
    assert final["links"].state == "skipped" and final["links"].note == "Exa free limit reached"
    assert p.summary == "Summary."


def test_portfolio_unreadable_kept_as_link():
    p, _ = run(ADA, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), sources(github=FakeGitHub(user=None)))
    assert p.portfolio_url == "https://ada.dev"
    assert "Portfolio couldn't be read; shown as a link" in p.notes


def test_portfolio_never_reads_linkedin_or_github():
    pages = {"https://linkedin.com/in/ada": "x", "https://github.com/ada": "x"}
    c = ADA.model_copy(update={"portfolio_url": "https://linkedin.com/in/ada"})
    gh = FakeGitHub(user={**USER, "blog": "https://github.com/ada"})
    p, _ = run(c, REQ, sources(github=gh, pages=pages))
    assert p.portfolio_url is None
    assert "No portfolio found" in p.notes


def test_email_only_from_own_sources():
    li = LinkedInFacts(headline=None, location=None, email="ghost@x.dev", phone="+91 99999 88888", website=None, experience=[], education=[], skills=[])
    pdf = make_pdf("Experience Software Engineer at Infosys since 2020, Chennai, India.")
    p, _ = run(ADA, REQ, sources(llm=FakeLLM(linkedin=li)), pdf)
    assert p.email is None
    assert p.phone is None


def test_social_links_ignored():
    readme = "https://x.com/ada https://medium.com/@ada https://youtube.com/@ada"
    p, _ = run(ADA, REQ, sources(github=FakeGitHub(user={**USER, "bio": ""}, readme=readme)))
    assert p.other_links == []


def test_portfolio_email_beats_github_email_even_with_bad_pdf():
    gh = FakeGitHub(user={**USER, "email": "gh@x.dev"})
    pf = PortfolioFacts(headline=None, email="me@ada.dev", phone=None, skills=[])
    s = sources(github=gh, pages={"https://ada.dev": "Mail me@ada.dev"}, llm=FakeLLM(portfolio=pf))
    p, _ = run(ADA, REQ, s, pdf=b"not a pdf")
    assert p.email.value == "me@ada.dev"
    assert p.email.source_url == "https://ada.dev"
