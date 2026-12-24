import json
from pathlib import Path

import pytest
from fpdf import FPDF

from app.llm import EducationFact, ExperienceFact, LinkedInFacts, PortfolioFacts
from app.models import Analysis, Candidate, Education, Experience, LookupRequest, Point
from app.pipeline import Sources, build_profile, candidate_from_document, find_candidates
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

    def people(self, query):
        if self.error:
            raise self.error
        return self._people

    def on_domains(self, query, domains):
        if self.error:
            raise self.error
        return self._domains

    def contents(self, url):
        return None


class FakeGoogle:
    def __init__(self, hits=(), error=None):
        self.hits, self.error, self.queries = list(hits), error, []

    def search(self, query):
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.hits


ADA_SOCIAL = {"ada": ["https://www.linkedin.com/in/ada"]}


class FakeGitHub:
    def __init__(self, user=USER, repos=REPOS, readme="", found=(), error=None, users=None, social=ADA_SOCIAL, by_email=None):
        self._user, self._repos, self._readme, self._found, self.error = user, repos, readme, list(found), error
        self.users, self.social, self.by_email = users, social, by_email or {}
        self.looked_up = []

    def social_accounts(self, username):
        return self.social.get(username, [])

    def logins_by_email(self, email):
        return self.by_email.get(email, [])

    def user(self, username):
        if self.error:
            raise self.error
        self.looked_up.append(username)
        return self.users.get(username) if self.users is not None else self._user

    def repos(self, username):
        return self._repos

    def profile_readme(self, username):
        return self._readme

    def search_users(self, name, limit=5):
        if self.error:
            raise self.error
        return self._found


class FakeLLM:
    def __init__(self, groups=(), linkedin=None, portfolio=None, parsed=LookupRequest(name="Ada Lovelace")):
        self.groups = list(groups)
        self.parsed = parsed
        self.portfolio = portfolio or PortfolioFacts(headline=None, email=None, phone=None, skills=[])
        self.linkedin = linkedin or LinkedInFacts(name=None, headline=None, location=None, email=None, phone=None, website=None, experience=[], education=[], skills=[])

    def parse_query(self, text):
        return self.parsed

    def group_candidates(self, req, hits, users):
        return self.groups

    def extract_linkedin(self, text):
        return self.linkedin

    def extract_portfolio(self, text):
        return self.portfolio

    def write_summary(self, profile):
        return "Summary.", ANALYSIS


ANALYSIS = Analysis(
    level="Intermediate", level_reason="Five years at Infosys",
    strengths=[Point(text="Python", evidence="Main language in repos", source_url="https://github.com/ada")],
    gaps=[], unclear=[], pitch_areas=["Cloud"],
)
THIN = "Not enough data to judge strengths and gaps. Search again with their resume or LinkedIn PDF attached."


def sources(exa=None, github=None, pages=None, llm=None, google=None):
    pages = pages or {}
    return Sources(exa=exa or FakeExa(), github=github or FakeGitHub(), read_page=lambda url: pages.get(url), llm=llm or FakeLLM(), google=google)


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


def test_find_candidates_link_comes_first_and_is_not_pinned():
    out = find_candidates(LookupRequest(name="Ada", github_url="https://github.com/ada", city="Pune"), sources(llm=FakeLLM()))
    assert out[0].from_link and not out[0].pinned and out[0].why == "From your link"
    assert out[0].github_url == "https://github.com/ada"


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


class RecordingLLM(FakeLLM):
    def group_candidates(self, req, hits, users):
        self.hits = hits
        return self.groups


def test_find_candidates_adds_google_hits_exa_missed():
    exa_hit = SearchHit("https://linkedin.com/in/ada", "Ada Lovelace", "Exa text")
    google = FakeGoogle(hits=[SearchHit("https://linkedin.com/in/ada", "Ada", "dup"), SearchHit("https://linkedin.com/in/rithika", "Rithika", "CIT")])
    llm = RecordingLLM(groups=[Candidate(id="z", name="Rithika", linkedin_url="https://linkedin.com/in/rithika", why="w")])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[exa_hit]), llm=llm, google=google))
    assert [h.text for h in llm.hits] == ["Exa text", "CIT"]
    assert google.queries == ["Ada Lovelace Infosys Chennai"]
    assert out[0].linkedin_url == "https://linkedin.com/in/rithika"


def test_find_candidates_google_alone_is_enough():
    google = FakeGoogle(hits=[SearchHit("https://linkedin.com/in/rithika", "Rithika", "CIT")])
    llm = FakeLLM(groups=[Candidate(id="z", name="Rithika", linkedin_url="https://linkedin.com/in/rithika", why="w")])
    s = sources(exa=FakeExa(error=SourceLimitError("Exa")), github=FakeGitHub(error=SourceUnavailable("GitHub", "x")), llm=llm, google=google)
    assert find_candidates(REQ, s)[0].linkedin_url == "https://linkedin.com/in/rithika"


def test_find_candidates_all_three_down_raises():
    s = sources(exa=FakeExa(error=SourceLimitError("Exa")), github=FakeGitHub(error=SourceUnavailable("GitHub", "x")), google=FakeGoogle(error=SourceLimitError("Google")))
    with pytest.raises(SourceLimitError):
        find_candidates(REQ, s)


def test_build_profile_full():
    readme = "LeetCode https://leetcode.com/u/ada and https://x.com/ada"
    li = LinkedInFacts(
        name=None,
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
    assert p.analysis == ANALYSIS and THIN not in p.notes
    assert "https://github.com/ada" in p.sources and "https://ada.dev" in p.sources
    assert all(u.startswith("http") for u in p.sources)


def test_build_profile_minimal():
    c = Candidate(id="c1", name="Ada", why="x")
    p, steps = run(c, LookupRequest(name="Ada"), sources())
    assert p.github is None
    for note in ["No GitHub account found. Search again with their resume or LinkedIn PDF attached to check for a linked GitHub.", "No LinkedIn profile found", "No portfolio found"]:
        assert note in p.notes
    assert p.summary == "Summary."
    assert p.analysis is None and THIN in p.notes
    assert steps[-1].key == "summary" and steps[-1].state == "done"


def test_build_profile_headline_only_without_pdf():
    p, steps = run(ADA, REQ, sources(github=FakeGitHub(user=None)))
    assert p.headline.value == "SE at Infosys" and p.headline.source_url == "https://linkedin.com/in/ada"
    assert "Headline only. Search again with their resume or LinkedIn PDF attached for full history." in p.notes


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
    p, _ = run(LINKED_ADA, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), sources(github=FakeGitHub(user=None)))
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
    li = LinkedInFacts(name=None, headline=None, location=None, email="ghost@x.dev", phone="+91 99999 88888", website=None, experience=[], education=[], skills=[])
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


def gh_user(login, **kw):
    return {**USER, "login": login, "html_url": f"https://github.com/{login}", "name": None, "location": None, "blog": "", "bio": "", **kw}


NOGH = ADA.model_copy(update={"github_url": None})
LINKED_ADA = ADA.model_copy(update={"from_link": True})
LINKED_NOGH = NOGH.model_copy(update={"from_link": True})


def test_github_step_is_labelled_finding():
    _, steps = run(ADA, REQ, sources())
    assert steps[0].key == "github" and steps[0].label == "Finding GitHub"


def test_github_typed_by_user_is_trusted():
    gh = FakeGitHub(users={"x": gh_user("x")})
    p, _ = run(ADA.model_copy(update={"github_url": "https://github.com/x"}), REQ.model_copy(update={"github_url": "https://github.com/x"}), sources(github=gh))
    assert p.github.username == "x"
    assert p.github.confirmed_by == "you-provided" and p.github.source_url == "https://github.com/x"


def test_github_linked_from_portfolio():
    gh = FakeGitHub(users={"ada-codes": gh_user("ada-codes")})
    s = sources(github=gh, pages={"https://ada.dev": "My code: https://github.com/ada-codes"})
    p, _ = run(LINKED_NOGH, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), s)
    assert p.github.username == "ada-codes"
    assert p.github.confirmed_by == "self-linked" and p.github.source_url == "https://ada.dev"
    assert p.github_url == "https://github.com/ada-codes"


def test_github_linked_from_linkedin_pdf():
    gh = FakeGitHub(users={"ada-codes": gh_user("ada-codes")})
    pdf = make_pdf("Contact github.com/ada-codes (Other) Experience Software Engineer at Infosys")
    p, _ = run(NOGH, REQ, sources(github=gh), pdf)
    assert p.github.username == "ada-codes"
    assert p.github.confirmed_by == "self-linked" and p.github.source_url == "https://linkedin.com/in/ada"


def test_self_link_beats_search_suggestion():
    gh = FakeGitHub(users={"ada": USER, "ada-codes": gh_user("ada-codes")})
    s = sources(github=gh, pages={"https://ada.dev": "https://github.com/ada-codes"})
    p, _ = run(LINKED_ADA, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), s)
    assert p.github.username == "ada-codes" and p.github.confirmed_by == "self-linked"


def test_several_linked_accounts_most_active_first():
    gh = FakeGitHub(users={"old": gh_user("old", public_repos=2), "new": gh_user("new", public_repos=30)})
    s = sources(github=gh, pages={"https://ada.dev": "https://github.com/old https://github.com/new"})
    p, _ = run(LINKED_NOGH, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), s)
    assert p.github.username == "new"
    assert p.github.also == ["https://github.com/old"]


def test_name_and_city_alone_never_confirm():
    stranger = gh_user("ada", name="Ada Lovelace", location="Chennai")
    p, _ = run(ADA, REQ, sources(github=FakeGitHub(users={"ada": stranger}, social={})))
    assert p.github is None and p.github_url is None
    assert p.possible_github[0].username == "ada"
    assert {"name", "city"} <= set(p.possible_github[0].clues)
    assert "No GitHub account found. Search again with their resume or LinkedIn PDF attached to check for a linked GitHub." in p.notes


def test_dharshan_empty_lookalike_is_not_confirmed_or_shown():
    c = Candidate(id="c1", name="Dharshan", headline="SEO Analyst at HCL GUVI", linkedin_url="https://linkedin.com/in/dharshan-seo", why="x")
    req = LookupRequest(name="Dharshan", role="SEO Analyst", company="HCL GUVI")
    dead = gh_user("dharshan", name="silver_beard", public_repos=0)
    gh = FakeGitHub(found=[dead], users={"dharshan": dead}, social={})
    p, _ = run(c, req, sources(github=gh), make_pdf("Contact dharshan.seo@mail.com Experience SEO Analyst at HCL GUVI"))
    assert p.github is None and p.github_url is None
    assert p.possible_github == []
    assert p.projects == []


def test_social_accounts_listing_their_linkedin_confirms():
    p, _ = run(ADA, REQ, sources())
    assert p.github.username == "ada" and p.github.confirmed_by == "links-back"


def test_account_pointing_to_another_linkedin_is_dropped():
    other = gh_user("ada", name="Ada Lovelace", location="Chennai")
    gh = FakeGitHub(users={"ada": other}, social={"ada": ["https://linkedin.com/in/someone-else"]})
    p, _ = run(ADA, REQ, sources(github=gh))
    assert p.github is None and p.possible_github == []


def test_name_matches_are_ranked_by_clues():
    found = [gh_user("nope", name="Ada Lovelace"), gh_user("ada2", name="Ada Lovelace", company="@Infosys")]
    p, _ = run(NOGH, REQ, sources(github=FakeGitHub(found=found, users={}, social={})))
    assert p.github is None
    assert [g.username for g in p.possible_github] == ["ada2", "nope"]


def test_possible_box_keeps_five_and_hides_empty_accounts():
    found = [gh_user(f"ada{i}", name="Ada Lovelace") for i in range(7)] + [gh_user("empty", name="Ada Lovelace", public_repos=0)]
    p, _ = run(NOGH, REQ, sources(github=FakeGitHub(found=found, users={}, social={})))
    assert len(p.possible_github) == 5 and "empty" not in {g.username for g in p.possible_github}


def test_account_linking_back_to_portfolio_counts_without_name():
    gh = FakeGitHub(found=[gh_user("adax", blog="ada.dev")], users={})
    p, _ = run(LINKED_NOGH, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), sources(github=gh))
    assert p.github.username == "adax"
    assert p.github.confirmed_by == "links-back" and p.github.source_url == "https://github.com/adax"


def test_account_linking_back_to_linkedin_counts():
    gh = FakeGitHub(found=[gh_user("adax", bio="https://www.linkedin.com/in/ada/")], users={})
    p, _ = run(NOGH, REQ, sources(github=gh))
    assert p.github.username == "adax" and p.github.confirmed_by == "links-back"


def test_matching_public_email_counts():
    gh = FakeGitHub(found=[gh_user("adax", email="ada@x.dev")], users={})
    p, _ = run(NOGH, REQ, sources(github=gh), make_pdf("Contact ada@x.dev Experience Software Engineer at Infosys since 2020"))
    assert p.github.username == "adax" and p.github.confirmed_by == "same-email"


def test_email_search_finds_account_by_commit_email():
    gh = FakeGitHub(users={"quiet-ada": gh_user("quiet-ada")}, by_email={"ada@x.dev": ["quiet-ada"]}, social={})
    p, _ = run(NOGH, REQ, sources(github=gh), make_pdf("Contact ada@x.dev Experience Software Engineer at Infosys"))
    assert p.github.username == "quiet-ada" and p.github.confirmed_by == "same-email"


def test_emails_are_never_guessed():
    gh = FakeGitHub(users={}, social={})
    run(NOGH, REQ, sources(github=gh))
    assert gh.by_email == {} and not any("@" in u for u in gh.looked_up)


def test_no_pdf_hint_when_pdf_was_uploaded():
    p, _ = run(NOGH, REQ, sources(github=FakeGitHub(users={})), make_pdf("Experience Software Engineer"))
    assert "No GitHub account found" in p.notes


def test_email_must_match_whole_address():
    gh = FakeGitHub(found=[gh_user("adax", email="a@x.dev")], users={}, social={})
    p, _ = run(NOGH, REQ, sources(github=gh), make_pdf("Contact ada@x.dev Experience Software Engineer at Infosys since 2020"))
    assert p.github is None


def test_linkedin_username_is_tried_on_github():
    c = NOGH.model_copy(update={"linkedin_url": "https://linkedin.com/in/ada-codes-42"})
    gh = FakeGitHub(users={"adacodes": gh_user("adacodes")}, social={"adacodes": ["https://linkedin.com/in/ada-codes-42"]})
    p, _ = run(c, REQ, sources(github=gh))
    assert p.github.username == "adacodes" and p.github.confirmed_by == "links-back"


def test_reverse_search_on_github_finds_account():
    hit = SearchHit("https://github.com/lovelace-dev/lovelace-dev", "README", "Find me at linkedin.com/in/ada")
    gh = FakeGitHub(users={"lovelace-dev": gh_user("lovelace-dev", bio="linkedin.com/in/ada")}, social={})
    p, _ = run(NOGH, REQ, sources(exa=FakeExa(domains=[hit]), github=gh))
    assert p.github.username == "lovelace-dev" and p.github.confirmed_by == "links-back"


def test_github_pages_portfolio_names_the_account():
    gh = FakeGitHub(users={"adal": gh_user("adal")}, social={})
    p, _ = run(LINKED_NOGH, REQ.model_copy(update={"portfolio_url": "https://adal.github.io"}), sources(github=gh))
    assert p.github.username == "adal" and p.github.confirmed_by == "self-linked"


def test_several_name_matches_go_to_possible():
    found = [gh_user("ada1", name="Ada Lovelace", location="Chennai"), gh_user("ada2", name="Ada Lovelace", location="Chennai")]
    p, _ = run(NOGH, REQ, sources(github=FakeGitHub(found=found, users={}, social={})))
    assert p.github is None and {g.username for g in p.possible_github} == {"ada1", "ada2"}


def test_link_back_beats_lookalikes():
    found = [gh_user("ada1", name="Ada Lovelace", location="Chennai"), gh_user("adax", blog="https://ada.dev")]
    p, _ = run(LINKED_NOGH, REQ.model_copy(update={"portfolio_url": "https://ada.dev"}), sources(github=FakeGitHub(found=found, users={}, social={})))
    assert p.github.username == "adax" and p.github.confirmed_by == "links-back" and p.possible_github == []


def test_github_from_linkedin_page_text_needs_a_link_back():
    c = NOGH.model_copy(update={"linkedin_github": "https://github.com/ada-codes"})
    p, _ = run(c, REQ, sources(github=FakeGitHub(users={"ada-codes": gh_user("ada-codes")}, social={})))
    assert p.github is None
    assert "linked on their LinkedIn page" in p.possible_github[0].clues


def test_github_from_linkedin_page_text_with_link_back_confirms():
    c = NOGH.model_copy(update={"linkedin_github": "https://github.com/ada-codes"})
    gh = FakeGitHub(users={"ada-codes": gh_user("ada-codes")}, social={"ada-codes": ["https://linkedin.com/in/ada"]})
    p, _ = run(c, REQ, sources(github=gh))
    assert p.github.username == "ada-codes" and p.github.confirmed_by == "links-back"


def test_several_self_linked_accounts_are_all_kept():
    gh = FakeGitHub(users={"a1": gh_user("a1", public_repos=3), "a2": gh_user("a2", public_repos=9)})
    pdf = make_pdf("Contact github.com/a1 github.com/a2 Experience Software Engineer")
    p, _ = run(NOGH, REQ, sources(github=gh), pdf)
    assert p.github.username == "a2" and p.github.also == ["https://github.com/a1"]


def test_find_candidates_unpairs_name_lookalikes():
    hit = SearchHit("https://linkedin.com/in/ada", "Ada Lovelace - Infosys", "Software engineer")
    stranger = gh_user("ada9", name="Ada Lovelace")
    llm = FakeLLM(groups=[Candidate(id="z", name="Ada", linkedin_url="https://linkedin.com/in/ada", github_url="https://github.com/ada9", why="w")])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[hit]), github=FakeGitHub(found=[stranger]), llm=llm))
    assert out[0].linkedin_url == "https://linkedin.com/in/ada" and out[0].github_url is None
    assert out[1].github_url == "https://github.com/ada9" and out[1].linkedin_url is None


def test_find_candidates_keeps_pair_linked_in_text():
    hit = SearchHit("https://linkedin.com/in/ada", "Ada Lovelace - Infosys", "Code: github.com/ada9")
    llm = FakeLLM(groups=[Candidate(id="z", name="Ada", linkedin_url="https://linkedin.com/in/ada", github_url="https://github.com/ada9", why="w")])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[hit]), github=FakeGitHub(found=[gh_user("ada9")]), llm=llm))
    assert len(out) == 1 and out[0].github_url == "https://github.com/ada9"


def test_find_candidates_keeps_github_from_linkedin_text():
    hit = SearchHit("https://www.linkedin.com/in/ada/", "Ada Lovelace - Infosys", "About: my code lives at github.com/ada-codes")
    other = SearchHit("https://linkedin.com/in/bob", "Bob - Infosys", "github.com/bob")
    llm = FakeLLM(groups=[
        Candidate(id="z", name="Ada", linkedin_url="https://linkedin.com/in/ada", linkedin_github="https://github.com/forged", why="w"),
        Candidate(id="y", name="Bob", linkedin_url="https://linkedin.com/in/bob", why="w"),
    ])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[hit, other]), llm=llm))
    assert out[0].linkedin_github == "https://github.com/ada-codes"
    assert out[1].linkedin_github == "https://github.com/bob"


def test_failed_email_search_does_not_stop_github_step():
    class Flaky(FakeGitHub):
        def logins_by_email(self, email):
            raise SourceUnavailable("GitHub", "HTTP 422")
    p, _ = run(ADA, REQ, sources(github=Flaky()), make_pdf("Contact ada@x.dev Experience Software Engineer"))
    assert p.github.username == "ada"


RESUME = "Ada Lovelace\nada@x.dev | linkedin.com/in/ada | github.com/ada\nExperience Software Engineer at Infosys"


def test_candidate_from_document_takes_their_linkedin():
    c, req = candidate_from_document(RESUME)
    assert c.linkedin_url == "https://linkedin.com/in/ada" and req.linkedin_url == c.linkedin_url
    assert c.pinned and c.github_url is None


def test_document_mode_reads_pdf_first_and_trusts_its_github():
    li = LinkedInFacts(name="Ada Lovelace", headline="SE", location=None, email=None, phone=None, website=None, experience=[], education=[], skills=["Python"])
    gh = FakeGitHub(social={})
    c, req = candidate_from_document(RESUME)
    steps = []
    p = build_profile(c, req, make_pdf(RESUME), sources(github=gh, llm=FakeLLM(linkedin=li)), steps.append, from_document=True)
    assert [st.key for st in steps if st.state != "running"][:2] == ["linkedin", "github"]
    assert p.name == "Ada Lovelace"
    assert p.github.username == "ada" and p.github.confirmed_by == "self-linked"


def test_document_mode_never_name_searches_with_placeholder():
    class NoSearch(FakeGitHub):
        def search_users(self, name):
            raise AssertionError(name)
    llm = FakeLLM()
    c, req = candidate_from_document("Some resume text without links " * 3)
    p = build_profile(c, req, make_pdf("Some resume text without links " * 3), sources(github=NoSearch(users={}, social={}), llm=llm), lambda st: None, from_document=True)
    assert p.github is None and "Couldn't find their name in the PDF" in p.notes


SALEM = [Education(school="Government College of Engineering, Salem", degree="BE", start="2019", end="2023", source_url="https://linkedin.com/in/ada")]
SATURAM = [Experience(title="Big Data Engineer", company="Saturam", start="Aug 2023", end="Present", source_url="https://linkedin.com/in/ada")]


def test_find_candidates_attaches_linkedin_history_from_search():
    hit = SearchHit("https://linkedin.com/in/ada", "Ada", "text", SATURAM, SALEM)
    invented = [Education(school="Made Up", source_url="https://linkedin.com/in/x")]
    llm = FakeLLM(groups=[
        Candidate(id="a", name="Ada", linkedin_url="https://www.linkedin.com/in/ada/", why="w"),
        Candidate(id="b", name="Other", github_url="https://github.com/ada", why="w", education=invented),
    ])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[hit]), github=FakeGitHub(found=[USER]), llm=llm))
    assert out[0].education == SALEM and out[0].experience == SATURAM
    assert out[1].education == []


def test_build_profile_uses_search_history_without_pdf():
    c = ADA.model_copy(update={"education": SALEM, "experience": SATURAM})
    p, _ = run(c, REQ, sources(github=FakeGitHub(user=None)))
    assert p.education == SALEM and p.experience == SATURAM
    assert "Work and education from LinkedIn search data. Search again with their resume or LinkedIn PDF attached for skills and full details." in p.notes


LI_PHOTO = "https://media.licdn.com/dms/image/v2/X/profile-displayphoto-scale_200_200/0/1"
GH_PHOTO = "https://avatars.githubusercontent.com/u/1?v=4"


def test_find_candidates_photo_from_linkedin_then_github():
    hit = SearchHit("https://linkedin.com/in/ada", "Ada", "text", photo=LI_PHOTO)
    llm = FakeLLM(groups=[
        Candidate(id="a", name="Ada", linkedin_url="https://linkedin.com/in/ada", why="w"),
        Candidate(id="b", name="Ada", github_url="https://github.com/ada", why="w"),
    ])
    out = find_candidates(REQ, sources(exa=FakeExa(people=[hit]), github=FakeGitHub(found=[USER | {"avatar_url": GH_PHOTO}]), llm=llm))
    assert [c.photo_url for c in out] == [LI_PHOTO, GH_PHOTO]


def test_photo_url_only_from_known_image_hosts():
    assert Candidate(id="a", name="Ada", why="w", photo_url="https://evil.example/x.png").photo_url is None
    assert Candidate(id="a", name="Ada", why="w", photo_url="http://media.licdn.com/x").photo_url is None
    assert Candidate(id="a", name="Ada", why="w", photo_url=LI_PHOTO).photo_url == LI_PHOTO


def test_build_profile_keeps_photo_or_uses_github_avatar():
    p, _ = run(ADA.model_copy(update={"photo_url": LI_PHOTO}), REQ, sources(github=FakeGitHub(user=None)))
    assert p.photo_url == LI_PHOTO
    p, _ = run(ADA, REQ, sources(github=FakeGitHub(user=USER | {"avatar_url": GH_PHOTO})))
    assert p.github and p.photo_url == GH_PHOTO


def test_find_candidates_without_name_skips_name_search():
    from app.pipeline import NoEmailMatch
    class NoNameExa(FakeExa):
        def people(self, query):
            raise AssertionError("name search should not run")

    class NoNameGitHub(FakeGitHub):
        def search_users(self, name, limit=5):
            raise AssertionError("name search should not run")

    s = sources(exa=NoNameExa(), github=NoNameGitHub(social={}), llm=FakeLLM(), google=FakeGoogle(hits=[]))
    with pytest.raises(NoEmailMatch):
        find_candidates(LookupRequest(email="nobody@x.co"), s)


def test_find_candidates_orders_email_matches_first():
    from app.pipeline import find_candidates as fc
    gh = FakeGitHub(users={"sri14": gh_user("sri14", name="Sridevi K")}, by_email={"sri@x.dev": ["sri14"]}, social={}, found=[])
    llm = FakeLLM(groups=[
        Candidate(id="a", name="Sridevi M", linkedin_url="https://linkedin.com/in/sm", why="w"),
        Candidate(id="b", name="Sridevi K", github_url="https://github.com/sri14", why="w"),
    ])
    exa = FakeExa(people=[SearchHit("https://linkedin.com/in/sm", "Sridevi M", "x"), SearchHit("https://github.com/sri14", "sri14", "x")])
    out = fc(LookupRequest(name="Sridevi", email="sri@x.dev"), sources(exa=exa, github=gh, llm=llm))
    assert [(c.name, c.email_match) for c in out] == [("Sridevi K", True), ("Sridevi M", False)]


def test_find_candidates_email_only_no_name_no_match_raises():
    from app.pipeline import NoEmailMatch
    with pytest.raises(NoEmailMatch):
        find_candidates(LookupRequest(email="nobody@x.co"), sources(github=FakeGitHub(users={}, social={}), google=FakeGoogle(hits=[])))


def test_build_profile_sets_email_provided_and_feeds_github_email():
    gh = FakeGitHub(users={"quiet-ada": gh_user("quiet-ada")}, by_email={"ada@x.dev": ["quiet-ada"]}, social={})
    p, _ = run(NOGH, REQ.model_copy(update={"email": "ada@x.dev"}), sources(github=gh))
    assert p.email_provided == "ada@x.dev"
    assert p.github.username == "quiet-ada" and p.github.confirmed_by == "same-email"


def test_email_pages_never_push_name_search_over_budget():
    from app.llm import GROUP_BUDGET

    class Recording(FakeLLM):
        def group_candidates(self, req, hits, users):
            self.hits = hits
            return []

    names = [SearchHit(f"https://linkedin.com/in/s{i}", "Sridevi", "z" * 800) for i in range(GROUP_BUDGET // 800 + 2)]
    roster = SearchHit("https://college.edu/roster", "Roster", "sri@x.dev " + "r" * 700)
    class EmailOnlyGoogle(FakeGoogle):
        def search(self, query):
            return [roster] if query.startswith('"') else []

    llm = Recording()
    find_candidates(LookupRequest(name="Sridevi", email="sri@x.dev"),
                    sources(exa=FakeExa(people=names), github=FakeGitHub(users={}, social={}), llm=llm, google=EmailOnlyGoogle()))
    assert roster not in llm.hits and len(llm.hits) == len(names)


def test_similar_person_does_not_get_the_typed_github():
    gh = FakeGitHub(users={"x": gh_user("x")})
    other = ADA.model_copy(update={"github_url": None, "linkedin_url": "https://linkedin.com/in/someone-else"})
    p, _ = run(other, REQ.model_copy(update={"github_url": "https://github.com/x", "portfolio_url": "https://x.dev"}), sources(github=gh))
    assert not (p.github and p.github.confirmed_by == "you-provided")
    assert p.portfolio_url != "https://x.dev"


def test_linked_card_keeps_the_typed_github():
    gh = FakeGitHub(users={"x": gh_user("x")})
    linked = ADA.model_copy(update={"github_url": None, "from_link": True})
    p, _ = run(linked, REQ.model_copy(update={"github_url": "https://github.com/x"}), sources(github=gh))
    assert p.github.username == "x" and p.github.confirmed_by == "you-provided"


def test_grouping_cannot_set_link_or_email_tags():
    fake = Candidate(id="c1", name="Ada Lovelace", linkedin_url="https://linkedin.com/in/ada", why="x",
                     email_match=True, from_link=True, linkedin_via="Linked from their GitHub")
    exa = FakeExa(people=[SearchHit("https://linkedin.com/in/ada", "Ada Lovelace", "Ada")])
    out = find_candidates(REQ, sources(exa=exa, github=FakeGitHub(users={}, social={}), llm=FakeLLM(groups=[fake])))
    assert [(c.email_match, c.from_link, c.linkedin_via) for c in out] == [(False, False, None)]


SEARCHED = REQ.model_copy(update={"github_url": "https://github.com/adacodes"})


def test_pasted_github_is_first_possible_on_other_cards():
    gh = FakeGitHub(users={"adacodes": gh_user("adacodes", name="Ada Lovelace", public_repos=4)}, social={}, found=[])
    p, _ = run(NOGH, SEARCHED, sources(github=gh))
    assert p.github is None
    assert p.possible_github[0].username == "adacodes"
    assert "the GitHub you searched with" in p.possible_github[0].clues


def test_pasted_github_combines_when_it_links_this_linkedin():
    gh = FakeGitHub(users={"adacodes": gh_user("adacodes", public_repos=4)}, social={"adacodes": ["https://www.linkedin.com/in/ada"]}, found=[])
    p, _ = run(NOGH, SEARCHED, sources(github=gh))
    assert p.github.username == "adacodes" and p.github.confirmed_by == "links-back"


def test_pasted_github_combines_when_this_linkedin_mentions_it():
    gh = FakeGitHub(users={"adacodes": gh_user("adacodes", public_repos=4)}, social={}, found=[])
    p, _ = run(NOGH.model_copy(update={"linkedin_github": "https://github.com/adacodes"}), SEARCHED, sources(github=gh))
    assert p.github.username == "adacodes" and p.github.confirmed_by == "self-linked"


def test_profile_says_where_the_linkedin_came_from():
    gh = FakeGitHub(users={}, social={}, found=[])
    assert run(NOGH, REQ, sources(github=gh))[0].linkedin_via == "Found by search"
    linked = NOGH.model_copy(update={"from_link": True})
    assert run(linked, REQ.model_copy(update={"linkedin_url": "https://linkedin.com/in/ada"}), sources(github=gh))[0].linkedin_via == "From your link"


def test_picked_github_card_uses_that_github():
    card = Candidate(id="c3", name="Sanjeev Krishna S", github_url="https://github.com/Sanjeev-Krishna-S", why="GitHub user")
    gh = FakeGitHub(users={"Sanjeev-Krishna-S": gh_user("Sanjeev-Krishna-S", public_repos=4)}, social={}, found=[])
    p, _ = run(card, LookupRequest(name="Sanjeev krishna", company="VIT"), sources(github=gh))
    assert (p.github.username, p.github.confirmed_by) == ("Sanjeev-Krishna-S", "picked")
    assert p.possible_github == [] and not any(n.startswith("No GitHub") for n in p.notes)


def test_github_guessed_onto_a_linkedin_card_stays_a_guess():
    card = NOGH.model_copy(update={"github_url": "https://github.com/adax"})
    gh = FakeGitHub(users={"adax": gh_user("adax", name="Ada Lovelace", public_repos=4)}, social={}, found=[])
    p, _ = run(card, REQ, sources(github=gh))
    assert p.github is None and [g.username for g in p.possible_github] == ["adax"]


def test_possible_github_shows_up_to_five():
    users = {f"ada{i}": gh_user(f"ada{i}", name="Ada Lovelace", public_repos=i + 1) for i in range(7)}
    gh = FakeGitHub(users=users, social={}, found=list(users.values()))
    p, _ = run(NOGH, REQ, sources(github=gh))
    assert len(p.possible_github) == 5
