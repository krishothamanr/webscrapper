import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.llm import GROUP_RULES, LLM, keep_known_urls, verbatim_or_none
from app.models import Candidate, LookupRequest, Profile, Sourced
from pydantic import ValidationError
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import SearchHit


class FakeClient:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])


def cand(i, **urls):
    return Candidate(id=f"x{i}", name=f"P{i}", why="match", **urls)


def test_keep_known_urls_drops_invented():
    known = {"https://linkedin.com/in/ada"}
    out = keep_known_urls(
        [cand(1, github_url="https://github.com/fake", linkedin_url="https://www.linkedin.com/in/ada/"), cand(2, github_url="https://github.com/ghost")],
        known,
    )
    assert len(out) == 1
    assert out[0].github_url is None
    assert out[0].linkedin_url == "https://www.linkedin.com/in/ada/"
    assert out[0].id == "c1"


def test_keep_known_urls_caps_at_ten():
    known = {f"https://github.com/p{i}" for i in range(12)}
    out = keep_known_urls([cand(i, github_url=f"https://github.com/p{i}") for i in range(12)], known)
    assert [c.id for c in out] == [f"c{i}" for i in range(1, 11)]


def test_group_rules_ask_for_at_most_ten():
    assert "at most 10" in GROUP_RULES


def test_verbatim_email():
    assert verbatim_or_none("ada@x.dev", "Mail: ADA@X.DEV") == "ada@x.dev"
    assert verbatim_or_none("ada@x.dev", "no mail here") is None
    assert verbatim_or_none(None, "ada@x.dev") is None


def test_verbatim_phone():
    assert verbatim_or_none("+91 98765 43210", "Call 9876543210") == "+91 98765 43210"
    assert verbatim_or_none("+91 98765 43210", "Call 98765 00000 or 2019-2021") is None
    assert verbatim_or_none("12", "12") is None


def test_extract_linkedin_parses():
    reply = json.dumps({"name": "Ada", "headline": "Engineer", "location": None, "email": None, "phone": None, "website": None,
                        "experience": [{"title": "SE", "company": "Infosys", "start": "2020", "end": None, "description": None}],
                        "education": [], "skills": ["Python"]})
    client = FakeClient(reply)
    facts = LLM(client, "m").extract_linkedin("text")
    assert facts.experience[0].company == "Infosys"
    assert client.calls[0]["model"] == "m"
    assert client.calls[0]["temperature"] == 0
    assert client.calls[0]["response_format"]["type"] == "json_schema"


def test_extract_retries_once_then_raises():
    client = FakeClient("not json", "{}")
    with pytest.raises(SourceUnavailable) as e:
        LLM(client, "m").extract_portfolio("text")
    assert e.value.service == "LLM"
    assert len(client.calls) == 2


def test_extract_retry_recovers():
    client = FakeClient("not json", json.dumps({"headline": None, "email": None, "phone": None, "skills": ["Go"]}))
    assert LLM(client, "m").extract_portfolio("text").skills == ["Go"]


def test_rate_limit_maps_to_source_limit():
    err = openai.RateLimitError("slow down", response=httpx.Response(429, request=httpx.Request("POST", "http://x")), body=None)
    with pytest.raises(SourceLimitError) as e:
        LLM(FakeClient(err), "m").write_summary(Profile(name="Ada"))
    assert e.value.service == "LLM"


def test_api_error_maps_to_unavailable():
    err = openai.APIConnectionError(request=httpx.Request("POST", "http://x"))
    with pytest.raises(SourceUnavailable):
        LLM(FakeClient(err), "m").extract_linkedin("text")


def test_group_candidates_returns_candidates_and_sends_hits():
    reply = json.dumps({"candidates": [{"id": "1", "name": "Ada", "linkedin_url": "https://linkedin.com/in/ada", "why": "Works at Infosys"}]})
    client = FakeClient(reply)
    out = LLM(client, "m").group_candidates(LookupRequest(name="Ada", company="Infosys"), [SearchHit("https://linkedin.com/in/ada", "Ada", "Infosys")], [])
    assert out[0].name == "Ada"
    assert "https://linkedin.com/in/ada" in client.calls[0]["messages"][-1]["content"]


def point(text, url="https://github.com/ada"):
    return {"text": text, "evidence": "seen in repos", "source_url": url}


def reply(strengths, gaps):
    analysis = {"level": "Beginner", "level_reason": "Student with small projects", "strengths": strengths, "gaps": gaps, "unclear": ["DSA"], "pitch_areas": ["Backend development"]}
    return json.dumps({"summary": "  Ada is a beginner; no backend work yet.  ", "analysis": analysis})


def test_write_summary_returns_summary_and_analysis():
    p = Profile(name="Ada", github_url="https://github.com/ada")
    summary, a = LLM(FakeClient(reply([point("Front-end")], [point("Backend")])), "m").write_summary(p)
    assert summary == "Ada is a beginner; no backend work yet."
    assert a.level == "Beginner" and a.level_reason == "Student with small projects"
    assert [x.text for x in a.strengths] == ["Front-end"] and [x.text for x in a.gaps] == ["Backend"]
    assert a.unclear == ["DSA"] and a.pitch_areas == ["Backend development"]


def test_write_summary_drops_unsourced_points():
    p = Profile(name="Ada", github_url="https://github.com/ada", skills=[Sourced(value="Go", source_url="uploaded LinkedIn PDF")])
    strengths = [point("Made up", "https://elsewhere.dev"), point("Go", "uploaded LinkedIn PDF")] + [point(f"S{i}") for i in range(6)]
    summary, a = LLM(FakeClient(reply(strengths, [point("Invented", "Python")])), "m").write_summary(p)
    assert [x.text for x in a.strengths] == ["Go", "S0", "S1", "S2", "S3"]
    assert a.gaps == []


def parsed(**fields):
    base = {"name": None, "email": None, "company": None, "city": None, "role": None, "github_url": None, "linkedin_url": None, "portfolio_url": None}
    return json.dumps(base | fields)


def test_parse_query_returns_lookup_request():
    text = "krishothaman studying in srm rmp, btech cse degree working at hcl guvi"
    client = FakeClient(parsed(name="krishothaman", company="hcl guvi", role="btech cse, srm rmp"))
    req = LLM(client, "m").parse_query(text)
    assert req == LookupRequest(name="krishothaman", company="hcl guvi", role="btech cse, srm rmp")
    assert text in client.calls[0]["messages"][1]["content"]


def test_parse_rules_ask_for_short_forms_in_full():
    client = FakeClient(parsed(name="Roshini", company="Government College of Engineering"))
    LLM(client, "m").parse_query("roshini studied at govt college of engg")
    system = client.calls[0]["messages"][0]["content"]
    assert "govt or gov -> Government" in system and "never expand" not in system


def test_parse_query_drops_links_not_in_text():
    client = FakeClient(parsed(name="Ada", github_url="https://github.com/ada", linkedin_url="https://linkedin.com/in/made-up"))
    req = LLM(client, "m").parse_query("Ada github.com/ada")
    assert req.github_url == "https://github.com/ada"
    assert req.linkedin_url is None


def test_parse_query_without_name_returns_none():
    assert LLM(FakeClient(parsed(company="Zoho")), "m").parse_query("someone at zoho") is None


def test_parse_nothing_returns_none():
    assert LLM(FakeClient(parsed()), "m").parse_query("hello") is None


def test_parse_email_only():
    client = FakeClient(parsed(name="Sridevi K", email="sridevi.k@zoho.com", company="Zoho"))
    req = LLM(client, "m").parse_query("sridevi.k@zoho.com")
    assert (req.name, req.email, req.company) == ("Sridevi K", "sridevi.k@zoho.com", "Zoho")


def test_parse_email_case_and_punctuation():
    req = LLM(FakeClient(parsed(email="Sridevi@Gmail.com.")), "m").parse_query("find Sridevi@Gmail.com.")
    assert req.email == "sridevi@gmail.com"


def test_parse_drops_invented_email():
    req = LLM(FakeClient(parsed(name="Ada", email="ada@made.up")), "m").parse_query("Ada Lovelace")
    assert req.email is None and req.name == "Ada"


def test_parse_drops_name_not_in_email_when_no_name_typed():
    req = LLM(FakeClient(parsed(name="Xavier", email="xyz123@gmail.com")), "m").parse_query("xyz123@gmail.com")
    assert req.name is None and req.email == "xyz123@gmail.com"


def test_parse_drops_company_from_personal_domain():
    req = LLM(FakeClient(parsed(name="Sridevi", email="sridevi@gmail.com", company="Gmail")), "m").parse_query("sridevi@gmail.com")
    assert req.company is None and req.name == "Sridevi"


def test_parse_link_only():
    client = FakeClient(parsed(github_url="https://github.com/sridevi14/"))
    req = LLM(client, "m").parse_query("https://github.com/sridevi14/")
    assert req.name is None and req.github_url == "https://github.com/sridevi14/"


def test_parse_query_uses_small_model():
    client = FakeClient(parsed(name="Ada"))
    LLM(client, "big", small_model="small").parse_query("Ada")
    assert client.calls[0]["model"] == "small"


def test_gpt_oss_models_think_less():
    client = FakeClient(parsed(name="Ada"), parsed(name="Ada"))
    LLM(client, "openai/gpt-oss-120b").parse_query("Ada")
    LLM(client, "llama").parse_query("Ada")
    assert client.calls[0]["reasoning_effort"] == "low"
    assert "reasoning_effort" not in client.calls[1]


def test_configured_reasoning_effort_applies_to_any_model():
    client = FakeClient(parsed(name="Ada"))
    LLM(client, "qwen", reasoning_effort="none").parse_query("Ada")
    assert client.calls[0]["reasoning_effort"] == "none"


def limit_error():
    return openai.RateLimitError("limit", response=httpx.Response(429, request=httpx.Request("POST", "http://x")), body=None)


def test_falls_back_to_small_model_when_big_model_is_out():
    client = FakeClient(limit_error(), json.dumps({"headline": None, "email": None, "phone": None, "skills": ["Go"]}))
    facts = LLM(client, "big", small_model="small").extract_portfolio("text")
    assert facts.skills == ["Go"]
    assert [c["model"] for c in client.calls] == ["big", "small"]


def test_limit_on_both_models_raises():
    with pytest.raises(SourceLimitError):
        LLM(FakeClient(limit_error(), limit_error()), "big", small_model="small").extract_portfolio("text")


def test_group_candidates_sends_history_but_schema_hides_it():
    from app.models import Education, Experience
    from app.sources.exa import SearchHit
    src = "https://linkedin.com/in/r"
    hit = SearchHit(src, "Roshini M", "x" * 2000, [Experience(title="Engineer", company="Saturam", start="Aug 2023", end="Present", source_url=src)],
                    [Education(school="Government College of Engineering, Salem", degree="BE", start="2019", end="2023", source_url=src)])
    client = FakeClient(json.dumps({"candidates": []}))
    LLM(client, "m").group_candidates(LookupRequest(name="Roshini"), [hit], [])
    sent = json.loads(client.calls[0]["messages"][1]["content"])["search_results"][0]
    assert sent["work"] == ["Engineer at Saturam (Aug 2023 - Present)"]
    assert sent["education"] == ["Government College of Engineering, Salem, BE, 2019-2023"]
    schema = json.dumps(client.calls[0]["response_format"])
    assert "education" not in schema and "experience" not in schema


def test_lookup_request_needs_one_clue():
    with pytest.raises(ValidationError):
        LookupRequest()
    assert LookupRequest(email="a@b.co").email == "a@b.co"
    assert LookupRequest(github_url="https://github.com/x").name is None
    assert LookupRequest(name="Ada").name == "Ada"


def test_old_profile_dict_still_validates():
    p = Profile.model_validate({"name": "Ada", "github": None, "possible_github": [], "notes": []})
    assert p.hidden_github == [] and p.email_provided is None


def test_extras_that_fit_keeps_small_and_drops_over_budget():
    from app.llm import GROUP_BUDGET, extras_that_fit
    from app.sources.exa import SearchHit
    small = [SearchHit(f"https://x.dev/{i}", "t", "y" * 50) for i in range(3)]
    req = LookupRequest(name="Sridevi")
    assert extras_that_fit(req, [], [], small) == small
    big = [SearchHit(f"https://big.dev/{i}", "t", "z" * 800) for i in range(GROUP_BUDGET // 800 + 2)]
    assert extras_that_fit(req, big, [], small) == []
    users = [{"login": f"u{i}", "bio": "b" * 2000} for i in range(GROUP_BUDGET // 2000 + 1)]
    assert extras_that_fit(req, [], users, small) == []


def test_request_email_is_cleaned_or_rejected_even_without_parse():
    import pytest
    from pydantic import ValidationError
    assert LookupRequest(email="  Sridevi@Gmail.com. ").email == "sridevi@gmail.com"
    for bad in ("abc", "x@", "@y.com", "a b@y.com"):
        with pytest.raises(ValidationError):
            LookupRequest(email=bad)
    assert LookupRequest(name="Ada", email="").email is None


def test_parse_drops_a_link_that_is_not_a_web_address():
    req = LLM(FakeClient(parsed(name="Ada", portfolio_url="ftp://ada.dev")), "m").parse_query("Ada ftp://ada.dev")
    assert req.name == "Ada" and req.portfolio_url is None


def test_parse_keeps_a_two_word_company_together():
    req = LLM(FakeClient(parsed(name="balaji anand", company="hcl", role="guvi")), "m").parse_query("balaji anand hcl guvi")
    assert (req.company, req.role) == ("hcl guvi", None)
    req = LLM(FakeClient(parsed(name="Ada", company="hcl", role="guvi, python")), "m").parse_query("Ada HCL GUVI python")
    assert (req.company, req.role) == ("HCL GUVI", "python")


def test_parse_leaves_separate_company_and_role_alone():
    req = LLM(FakeClient(parsed(name="Ada", company="Zoho", role="developer")), "m").parse_query("Ada developer at Zoho")
    assert (req.company, req.role) == ("Zoho", "developer")


class NoCallClient:
    @property
    def chat(self):
        raise AssertionError("bare username should not call the LLM")


def test_bare_username_becomes_a_github_link_without_the_llm():
    llm = LLM(NoCallClient(), "m")
    for typed, login in (("sridevi14", "sridevi14"), (" @Sri-Devi ", "Sri-Devi"), ("@sridevi", "sridevi")):
        req = llm.parse_query(typed)
        assert (req.github_url, req.name) == (f"https://github.com/{login}", None)


def test_plain_word_is_still_a_name():
    req = LLM(FakeClient(parsed(name="Sridevi")), "m").parse_query("sridevi")
    assert req.name == "Sridevi" and req.github_url is None


def test_summary_never_sees_or_cites_unverified_accounts():
    from app.models import PossibleGitHub, PossibleLinkedIn
    guess = "https://github.com/SanjeevKrishna2470"
    p = Profile(name="Sanjeev Krishna", linkedin_url="https://linkedin.com/in/sk",
                possible_github=[PossibleGitHub(username="SanjeevKrishna2470", url=guess, public_repos=26, clues=["name"])],
                possible_linkedin=[PossibleLinkedIn(url="https://linkedin.com/in/other", name="Sanjeev K", clues=["name"])])
    client = FakeClient(reply([point("GitHub activity", guess)], []))
    _, a = LLM(client, "m").write_summary(p)
    sent = client.calls[0]["messages"][-1]["content"]
    assert "SanjeevKrishna2470" not in sent and "linkedin.com/in/other" not in sent
    assert a.strengths == []
