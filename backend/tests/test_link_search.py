import pytest

from app.link_search import LinkError, linked_candidate
from app.llm import PortfolioFacts
from app.models import Education, LookupRequest
from app.pipeline import find_candidates
from app.sources.exa import SearchHit
from tests.test_pipeline import FakeExa, FakeGitHub, FakeLLM, gh_user, sources

GH = "https://github.com/sridevi14"
LI = "https://linkedin.com/in/sridevi-k"
PHOTO = "https://media.licdn.com/dms/image/v2/X/p/0/1"
LI_HIT = SearchHit(LI, "Sridevi K - Zoho | LinkedIn", "text",
                   education=[Education(school="Chennai Institute of Technology", source_url=LI)], photo=PHOTO)


class LinkExa(FakeExa):
    def __init__(self, page=None, **kw):
        super().__init__(**kw)
        self.page, self.asked = page, []

    def contents(self, url):
        self.asked.append(url)
        return self.page


def gh(**users):
    return FakeGitHub(users=users, social={}, found=[])


def test_github_link_candidate():
    user = gh_user("sridevi14", name="Sridevi K", location="Chennai")
    c = linked_candidate(LookupRequest(github_url=GH + "/"), sources(github=gh(sridevi14=user)))
    assert (c.name, c.github_url, c.location, c.from_link, c.why, c.pinned) == ("Sridevi K", GH, "Chennai", True, "From your link", False)


def test_github_link_user_without_name():
    user = gh_user("sridevi14", name=None, blog=None, bio=None)
    assert linked_candidate(LookupRequest(github_url=GH), sources(github=gh(sridevi14=user))).name == "sridevi14"


def test_github_link_missing_user_raises():
    with pytest.raises(LinkError) as e:
        linked_candidate(LookupRequest(github_url=GH), sources(github=gh()))
    assert e.value.kind == "GitHub"


def test_linkedin_link_candidate():
    c = linked_candidate(LookupRequest(linkedin_url=LI), sources(exa=LinkExa(page=LI_HIT)))
    assert (c.name, c.linkedin_url, c.photo_url, c.from_link) == ("Sridevi K", LI, PHOTO, True)
    assert c.education[0].school == "Chennai Institute of Technology"


def test_linkedin_link_unreadable_raises():
    with pytest.raises(LinkError) as e:
        linked_candidate(LookupRequest(linkedin_url=LI), sources(exa=LinkExa(page=None)))
    assert e.value.kind == "LinkedIn"


def test_both_links_one_card():
    user = gh_user("sridevi14", name="sri dev")
    c = linked_candidate(LookupRequest(linkedin_url=LI, github_url=GH), sources(exa=LinkExa(page=LI_HIT), github=gh(sridevi14=user)))
    assert (c.name, c.linkedin_url, c.github_url) == ("Sridevi K", LI, GH)


def test_portfolio_link_candidate():
    llm = FakeLLM(portfolio=PortfolioFacts(name="Sridevi K", headline=None, email=None, phone=None, skills=[]))
    s = sources(pages={"https://sri.dev": "Hi, I am Sridevi K"}, llm=llm)
    c = linked_candidate(LookupRequest(portfolio_url="https://sri.dev"), s)
    assert (c.name, c.portfolio_url, c.from_link) == ("Sridevi K", "https://sri.dev", True)


def test_portfolio_name_must_be_on_page():
    llm = FakeLLM(portfolio=PortfolioFacts(name="Invented Person", headline=None, email=None, phone=None, skills=[]))
    s = sources(pages={"https://sri.dev": "My site"}, llm=llm)
    assert linked_candidate(LookupRequest(portfolio_url="https://sri.dev", name="Sridevi"), s).name == "Sridevi"
    assert linked_candidate(LookupRequest(portfolio_url="https://sri.dev"), s) is None


def test_find_candidates_link_first_then_similar_no_duplicate():
    user = gh_user("sridevi14", name="Sridevi K")
    llm = FakeLLM(groups=[
        __import__("app.models", fromlist=["Candidate"]).Candidate(id="a", name="Sridevi K", github_url=GH, why="w"),
        __import__("app.models", fromlist=["Candidate"]).Candidate(id="b", name="Sridevi M", linkedin_url="https://linkedin.com/in/sm", why="w"),
    ])
    exa = LinkExa(people=[SearchHit("https://linkedin.com/in/sm", "Sridevi M", "x"), SearchHit(GH, "sridevi14", "x")])
    out = find_candidates(LookupRequest(github_url=GH), sources(exa=exa, github=gh(sridevi14=user), llm=llm))
    assert [(c.name, c.from_link) for c in out] == [("Sridevi K", True), ("Sridevi M", False)]
    assert not any(c.pinned for c in out)


def test_find_candidates_link_then_email_then_name_order():
    from app.models import Candidate
    user = gh_user("sridevi14", name="Sridevi K")
    other = gh_user("srip", name="Sridevi P")
    g = FakeGitHub(users={"sridevi14": user, "srip": other}, by_email={"sri@x.dev": ["srip"]}, social={}, found=[])
    llm = FakeLLM(groups=[Candidate(id="b", name="Sridevi M", linkedin_url="https://linkedin.com/in/sm", why="w")])
    exa = LinkExa(people=[SearchHit("https://linkedin.com/in/sm", "Sridevi M", "x")])
    out = find_candidates(LookupRequest(github_url=GH, email="sri@x.dev"), sources(exa=exa, github=g, llm=llm))
    assert [(c.name, c.from_link, c.email_match) for c in out] == [("Sridevi K", True, False), ("Sridevi P", False, True), ("Sridevi M", False, False)]


def test_github_link_with_linked_linkedin_merges():
    from app.models import Candidate
    user = gh_user("sridevi14", name="Sridevi K")
    g = FakeGitHub(users={"sridevi14": user}, social={"sridevi14": ["https://www.linkedin.com/in/sridevi-k"]}, found=[])
    exa = LinkExa(page=LI_HIT, people=[LI_HIT])
    llm = FakeLLM(groups=[Candidate(id="b", name="Sridevi K", linkedin_url=LI, why="w")])
    out = find_candidates(LookupRequest(github_url=GH), sources(exa=exa, github=g, llm=llm))
    assert len(out) == 1 and exa.asked == [LI]
    c = out[0]
    assert (c.github_url, c.linkedin_url, c.photo_url, c.from_link) == (GH, LI, PHOTO, True)
    assert c.education[0].school == "Chennai Institute of Technology"
    assert (c.linkedin_via, c.why) == ("Linked from their GitHub", "From your link · Linked from their GitHub")


def test_github_link_two_linkedins_attaches_none():
    user = gh_user("sridevi14", name="Sridevi K", bio="Also linkedin.com/in/someone-else")
    g = FakeGitHub(users={"sridevi14": user}, social={"sridevi14": ["https://www.linkedin.com/in/sridevi-k"]}, found=[])
    exa = LinkExa(page=LI_HIT)
    c = linked_candidate(LookupRequest(github_url=GH), sources(exa=exa, github=g))
    assert (c.linkedin_url, c.linkedin_via, c.why, exa.asked) == (None, None, "From your link", [])


def test_github_link_linkedin_unreadable_attaches_none():
    user = gh_user("sridevi14", name="Sridevi K")
    g = FakeGitHub(users={"sridevi14": user}, social={"sridevi14": ["https://www.linkedin.com/in/sridevi-k"]}, found=[])
    c = linked_candidate(LookupRequest(github_url=GH), sources(exa=LinkExa(page=None), github=g))
    assert (c.linkedin_url, c.linkedin_via, c.why, c.education) == (None, None, "From your link", [])


def test_linkedin_result_mentioning_github_merges_and_dedupes():
    from app.models import Candidate
    user = gh_user("sridevi14", name="Sridevi K")
    hit = SearchHit(LI.replace("://", "://www."), "Sridevi K - Zoho | LinkedIn", "Projects: github.com/Sridevi14",
                    education=[Education(school="Chennai Institute of Technology", source_url=LI)], photo=PHOTO)
    other = SearchHit("https://linkedin.com/in/sm", "Sridevi M", "x")
    llm = FakeLLM(groups=[
        Candidate(id="a", name="Sridevi K", linkedin_url=hit.url, why="w"),
        Candidate(id="b", name="Sridevi M", linkedin_url=other.url, why="w"),
    ])
    out = find_candidates(LookupRequest(github_url=GH), sources(exa=LinkExa(people=[hit, other]), github=gh(sridevi14=user), llm=llm))
    assert [(c.name, c.from_link) for c in out] == [("Sridevi K", True), ("Sridevi M", False)]
    c = out[0]
    assert (c.github_url, c.linkedin_url, c.photo_url) == (GH, hit.url, PHOTO)
    assert c.education[0].school == "Chennai Institute of Technology"
    assert (c.linkedin_via, c.why) == ("Their LinkedIn links this GitHub", "From your link · Their LinkedIn links this GitHub")


def test_two_linkedin_results_mentioning_github_attach_none():
    from app.models import Candidate
    user = gh_user("sridevi14", name="Sridevi K")
    hits = [SearchHit(f"https://linkedin.com/in/s{i}", "Sridevi K", "github.com/sridevi14") for i in range(2)]
    llm = FakeLLM(groups=[Candidate(id=f"c{i}", name="Sridevi K", linkedin_url=h.url, why="w") for i, h in enumerate(hits)])
    out = find_candidates(LookupRequest(github_url=GH), sources(exa=LinkExa(people=hits), github=gh(sridevi14=user), llm=llm))
    assert len(out) == 3 and (out[0].linkedin_url, out[0].linkedin_via) == (None, None)


def test_name_only_lookalike_not_merged():
    from app.models import Candidate
    user = gh_user("sridevi14", name="Sridevi K")
    hit = SearchHit(LI, "Sridevi K - Zoho | LinkedIn", "Software engineer at Zoho, Chennai")
    llm = FakeLLM(groups=[Candidate(id="a", name="Sridevi K", linkedin_url=LI, why="w")])
    exa = LinkExa(people=[hit])
    out = find_candidates(LookupRequest(github_url=GH), sources(exa=exa, github=gh(sridevi14=user), llm=llm))
    assert [(c.linkedin_url, c.github_url, c.why) for c in out] == [(None, GH, "From your link"), (LI, None, "w")]
    assert exa.asked == []


def test_profile_note_when_linkedin_via():
    from app.models import Candidate, Experience
    from app.pipeline import build_profile
    user = gh_user("sridevi14", name="Sridevi K")
    c = Candidate(
        id="l1", name="Sridevi K", github_url=GH, linkedin_url=LI, from_link=True, linkedin_via="Linked from their GitHub",
        why="From your link · Linked from their GitHub", experience=[Experience(title="Engineer", company="Zoho", source_url=LI)],
        education=LI_HIT.education,
    )
    p = build_profile(c, LookupRequest(github_url=GH), None, sources(github=gh(sridevi14=user)), lambda st: None)
    assert "LinkedIn confirmed: Linked from their GitHub" in p.notes
    assert (p.linkedin_url, p.github_url) == (LI, GH)
    assert p.experience[0].company == "Zoho" and p.education[0].school == "Chennai Institute of Technology"
