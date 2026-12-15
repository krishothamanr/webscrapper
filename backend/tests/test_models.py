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
