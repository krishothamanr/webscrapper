import pytest
from pydantic import ValidationError

from app.models import LookupRequest, Profile


def test_name_required_and_stripped():
    assert LookupRequest(name="  Ada  ").name == "Ada"
    with pytest.raises(ValidationError):
        LookupRequest(name="")
    with pytest.raises(ValidationError):
        LookupRequest(name="   ")


def test_blank_optionals_become_none():
    r = LookupRequest(name="Ada", company="", city="  ")
    assert r.company is None
    assert r.city is None


def test_profile_defaults_empty():
    p = Profile(name="A")
    assert p.projects == []
    assert p.email is None


def test_typed_profile_links_must_be_web_links():
    import pytest
    from pydantic import ValidationError
    from app.models import LookupRequest
    for bad in ("javascript:alert(1)", "data:text/html,x", "file:///etc/passwd", "ftp://x.dev"):
        with pytest.raises(ValidationError):
            LookupRequest(name="Ada", portfolio_url=bad)
    req = LookupRequest(name="Ada", github_url="github.com/ada", linkedin_url="https://linkedin.com/in/ada", portfolio_url="ada.dev")
    assert (req.github_url, req.portfolio_url) == ("https://github.com/ada", "https://ada.dev")
