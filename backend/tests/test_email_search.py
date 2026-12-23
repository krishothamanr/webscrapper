from app.email_search import email_matches
from app.sources.errors import SourceUnavailable
from app.sources.exa import SearchHit
from tests.test_pipeline import FakeGitHub, FakeGoogle, FakeLLM, gh_user, sources

EMAIL = "sridevi@gmail.com"


class EmailGitHub(FakeGitHub):
    def __init__(self, error=None, **kw):
        super().__init__(**kw)
        self.email_error = error

    def logins_by_email(self, email):
        if self.email_error:
            raise self.email_error
        return super().logins_by_email(email)


def run(github=None, google=None):
    return email_matches(EMAIL, sources(github=github or EmailGitHub(users={}, social={}), google=google, llm=FakeLLM()))


def test_github_email_match_becomes_own_card():
    gh = EmailGitHub(users={"sri14": gh_user("sri14", name="Sridevi K", avatar_url="https://avatars.githubusercontent.com/u/9")},
                     by_email={EMAIL: ["sri14"]}, social={})
    cards, plain = run(github=gh)
    assert [(c.github_url, c.name, c.email_match, c.why) for c in cards] == [("https://github.com/sri14", "Sridevi K", True, "Same email on GitHub")]
    assert cards[0].photo_url == "https://avatars.githubusercontent.com/u/9" and plain == []


def test_google_profile_page_with_email_is_match():
    hit = SearchHit("https://linkedin.com/in/sri", "Sridevi P - Zoho | LinkedIn", "Contact SRIDEVI@gmail.com")
    cards, plain = run(google=FakeGoogle(hits=[hit]))
    assert [(c.linkedin_url, c.name, c.email_match) for c in cards] == [("https://linkedin.com/in/sri", "Sridevi P", True)]
    assert plain == []


def test_google_other_page_with_email_is_plain_hit():
    hit = SearchHit("https://college.edu/roster", "CSE roster", "Sridevi sridevi@gmail.com, Arun arun@gmail.com")
    cards, plain = run(google=FakeGoogle(hits=[hit]))
    assert cards == [] and plain == [hit]


def test_google_page_without_email_ignored():
    hit = SearchHit("https://linkedin.com/in/other", "Other", "nothing here")
    assert run(google=FakeGoogle(hits=[hit])) == ([], [])


def test_email_sources_down_still_returns():
    hit = SearchHit("https://leetcode.com/u/sri", "sri - LeetCode", "sridevi@gmail.com")
    cards, _ = run(github=EmailGitHub(error=SourceUnavailable("GitHub", "x"), users={}, social={}), google=FakeGoogle(hits=[hit]))
    assert [c.portfolio_url for c in cards] == ["https://leetcode.com/u/sri"]


def test_google_query_is_exact_email():
    google = FakeGoogle(hits=[])
    run(google=google)
    assert google.queries == ['"sridevi@gmail.com"']


def test_longer_email_containing_this_one_is_not_a_match():
    hit = SearchHit("https://linkedin.com/in/cab", "Cab - LinkedIn", "Contact xsridevi@gmail.com or sridevi@gmail.comx")
    assert run(google=FakeGoogle(hits=[hit])) == ([], [])


def test_github_limit_on_one_user_does_not_fail_the_search():
    from app.sources.errors import SourceLimitError
    gh = EmailGitHub(users={}, by_email={EMAIL: ["sri14"]}, social={})
    gh.error = SourceLimitError("GitHub")
    hit = SearchHit("https://linkedin.com/in/sri", "Sridevi P - LinkedIn", "sridevi@gmail.com")
    cards, _ = run(github=gh, google=FakeGoogle(hits=[hit]))
    assert [c.linkedin_url for c in cards] == ["https://linkedin.com/in/sri"]
