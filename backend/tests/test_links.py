from app.links import (
    github_logins,
    PersonClues,
    harvest_links,
    normalize_url,
    platform_of,
    search_hit_matches,
)


def clues(name, **kw):
    return PersonClues(name=name, company=kw.get("company"), city=kw.get("city"), github_username=kw.get("gh"), portfolio_host=kw.get("host"))


def test_normalize_url():
    assert normalize_url("HTTPS://www.LeetCode.com/u/ada/?tab=1#x") == "https://leetcode.com/u/ada"
    assert normalize_url("kaggle.com/ada") == "https://kaggle.com/ada"


def test_platform_of():
    assert platform_of("https://in.hackerrank.com/ada") == "HackerRank"
    assert platform_of("https://x.com/ada") is None
    assert platform_of("https://notleetcode.com/ada") is None


def test_harvest_links():
    text = "see [LC](https://leetcode.com/u/ada) and https://kaggle.com/ada. and again https://leetcode.com/u/ada/"
    assert harvest_links(text) == ["https://leetcode.com/u/ada", "https://kaggle.com/ada"]


def test_github_logins_with_or_without_scheme():
    text = "github.com/ada-codes (Other) https://www.GitHub.com/Old/repo github.com/sponsors/x github.com/ada-codes/"
    assert github_logins(text) == ["ada-codes", "Old"]


def test_search_hit_matches_name_and_clue():
    assert search_hit_matches(clues("Ada Lovelace", company="Infosys"), "", "Ada Lovelace · Engineer at Infosys")


def test_search_hit_matches_needs_a_clue():
    assert not search_hit_matches(clues("Ada Lovelace", company="Infosys"), "Ada Lovelace", "Engineer at Wipro")


def test_search_hit_matches_accents():
    assert search_hit_matches(clues("José Núñez", city="Madrid"), "", "Jose Nunez, Madrid")


def test_search_hit_matches_initials():
    assert search_hit_matches(clues("A. Kumar", company="TCS"), "", "Arun Kumar - TCS")


def test_search_hit_matches_surname_only():
    assert not search_hit_matches(clues("Arun Kumar", company="TCS"), "", "Vijay Kumar - TCS")


def test_search_hit_matches_no_clues_given():
    assert not search_hit_matches(clues("Ada Lovelace"), "Ada Lovelace", "Ada Lovelace profile")


def test_search_hit_matches_city_from_full_linkedin_location():
    clues = PersonClues("Krishothaman", None, "Chennai, Tamil Nadu, India (IN)", None, None)
    assert search_hit_matches(clues, "Krishothaman", "Chennai https://krishothaman.vercel.app/")
