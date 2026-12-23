import threading
import time

import pytest

import app.main as main
from app.db import now
from app.jobs import JobStore
from app.models import PossibleGitHub, Profile
from app.sources.errors import SourceUnavailable
from tests.conftest import sign_up
from tests.test_pipeline import FakeGitHub, FakeLLM, gh_user, sources

LI = "https://linkedin.com/in/ada"
POSSIBLE = [PossibleGitHub(username=u, url=f"https://github.com/{u}", public_repos=3, clues=["Similar name"]) for u in ("adax", "adab")]
BEFORE = Profile(name="Ada Lovelace", linkedin_url=LI, possible_github=POSSIBLE, summary="Old.").model_dump(mode="json")
USERS = {"adax": gh_user("adax", blog=""), "adab": gh_user("adab", blog="")}


@pytest.fixture
def setup(make_client, mailer, db):
    store = JobStore()
    gh = {"github": FakeGitHub(users=USERS, social={})}
    main.app.dependency_overrides[main.get_sources] = lambda: sources(llm=FakeLLM(), **gh)
    main.app.dependency_overrides[main.get_jobs] = lambda: store
    c = sign_up(make_client())
    uid = db.users.find_one({"email": "ada@hclguvi.com"})["_id"]
    sid = db.searches.insert_one({"user_id": uid, "label": "Ada", "request": {"name": "Ada Lovelace", "city": "Chennai"},
                                  "created_at": now(), "profiles": [{"key": "k1", "profile": BEFORE}]}).inserted_id
    pin = c.post("/api/pins", json={"search_id": str(sid), "key": "k1"}).json()
    c.patch(f"/api/pins/{pin['id']}", json={"note": "call Friday"})
    yield c, db, sid, pin["id"], gh
    store.pool.shutdown(wait=True, cancel_futures=True)


def wait(c, job_id):
    for _ in range(200):
        job = c.get(f"/api/profiles/{job_id}").json()
        if job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job never finished")


def confirm(c, username="adax", **kw):
    r = c.post("/api/profiles/k1/github", json={"username": username, **kw})
    return r, (wait(c, r.json()["job_id"]) if r.status_code == 202 else None)


def stored(db, sid, pin_id):
    from bson import ObjectId
    entry = db.searches.find_one({"_id": sid})["profiles"][0]
    return entry, db.pins.find_one({"_id": ObjectId(pin_id)})


def test_confirm_updates_search_and_pin_keeps_note(setup):
    c, db, sid, pin_id, _ = setup
    r, job = confirm(c)
    assert r.status_code == 202 and job["status"] == "done"
    assert job["profile"]["github"]["confirmed_by"] == "verified"
    entry, pin = stored(db, sid, pin_id)
    assert entry["profile"]["github"]["username"] == "adax" and entry["before_github"]["summary"] == "Old."
    assert pin["profile"]["github"]["username"] == "adax" and pin["note"] == "call Friday" and pin["before_github"] == BEFORE
    assert [s["key"] for s in job["steps"]] == ["github", "portfolio", "links", "summary"]


def test_confirm_updates_pin_when_search_deleted(setup):
    c, db, sid, pin_id, _ = setup
    c.delete(f"/api/history/{sid}")
    _, job = confirm(c)
    assert job["status"] == "done"
    assert c.get(f"/api/pins/{pin_id}").json()["profile"]["github"]["username"] == "adax"


def test_confirm_other_users_key_404(setup, make_client):
    bob = sign_up(make_client(), email="bob@hclguvi.com")
    assert bob.post("/api/profiles/k1/github", json={"username": "adax"}).status_code == 404


def test_confirm_username_not_in_possible_422(setup):
    c, *_ = setup
    assert c.post("/api/profiles/k1/github", json={"username": "stranger"}).status_code == 422


def test_confirm_conflict_409_then_force_202(setup):
    c, db, sid, pin_id, gh = setup
    gh["github"] = FakeGitHub(users=USERS, social={"adax": ["https://www.linkedin.com/in/someone-else"]})
    r = c.post("/api/profiles/k1/github", json={"username": "adax"})
    assert r.status_code == 409 and r.json() == {"detail": "conflict", "linkedin_url": "https://linkedin.com/in/someone-else"}
    r, job = confirm(c, force=True)
    assert r.status_code == 202 and job["status"] == "done"


def test_confirm_busy_409(setup):
    c, db, sid, pin_id, gh = setup
    gate = threading.Event()

    class Slow(FakeGitHub):
        def repos(self, username):
            gate.wait(5)
            return super().repos(username)

    gh["github"] = Slow(users=USERS, social={})
    first = c.post("/api/profiles/k1/github", json={"username": "adax"})
    assert first.status_code == 202
    second = c.post("/api/profiles/k1/github", json={"username": "adab"})
    gate.set()
    assert second.status_code == 409 and second.json() == {"detail": "busy"}
    wait(c, first.json()["job_id"])


def test_confirm_failure_saves_nothing(setup):
    c, db, sid, pin_id, gh = setup

    class Down(FakeGitHub):
        def repos(self, username):
            raise SourceUnavailable("GitHub", "down")

    gh["github"] = Down(users=USERS, social={})
    _, job = confirm(c)
    assert job["status"] == "error" and job["error"] == "Couldn't read GitHub right now. Try again later."
    entry, pin = stored(db, sid, pin_id)
    assert entry["profile"] == BEFORE and "before_github" not in entry and pin["profile"] == BEFORE


def test_remove_restores_before_and_clears_it(setup):
    c, db, sid, pin_id, _ = setup
    confirm(c)
    r = c.post("/api/profiles/k1/github/remove")
    assert r.status_code == 200 and r.json() == BEFORE
    entry, pin = stored(db, sid, pin_id)
    assert entry["profile"] == BEFORE and "before_github" not in entry and pin["profile"] == BEFORE and "before_github" not in pin
    assert c.post("/api/profiles/k1/github/remove").status_code == 404


def test_second_confirm_overwrites_before(setup):
    c, db, sid, pin_id, _ = setup
    confirm(c, "adax")
    c.post("/api/profiles/k1/github/remove")
    confirm(c, "adab")
    assert c.post("/api/profiles/k1/github/remove").json() == BEFORE


def test_hide_and_unhide_updates_all_copies(setup):
    c, db, sid, pin_id, _ = setup
    r = c.post("/api/profiles/k1/hidden", json={"username": "adab", "hidden": True})
    assert r.status_code == 200 and r.json()["hidden_github"] == ["adab"]
    entry, pin = stored(db, sid, pin_id)
    assert entry["profile"]["hidden_github"] == ["adab"] and pin["profile"]["hidden_github"] == ["adab"]
    assert c.post("/api/profiles/k1/hidden", json={"username": "adab", "hidden": False}).json()["hidden_github"] == []


def test_pin_after_confirm_copies_confirmed_profile(setup):
    c, db, sid, pin_id, _ = setup
    c.delete(f"/api/pins/{pin_id}")
    confirm(c)
    pin = c.post("/api/pins", json={"search_id": str(sid), "key": "k1"}).json()
    assert c.get(f"/api/pins/{pin['id']}").json()["profile"]["github"]["username"] == "adax"


def test_remove_works_on_pin_made_after_confirm_once_search_deleted(setup):
    c, db, sid, pin_id, _ = setup
    c.delete(f"/api/pins/{pin_id}")
    confirm(c)
    c.post("/api/pins", json={"search_id": str(sid), "key": "k1"})
    c.delete(f"/api/history/{sid}")
    r = c.post("/api/profiles/k1/github/remove")
    assert r.status_code == 200 and r.json() == BEFORE


def test_hide_and_remove_wait_for_a_running_confirm(setup):
    c, db, sid, pin_id, gh = setup
    gate = threading.Event()

    class Slow(FakeGitHub):
        def repos(self, username):
            gate.wait(5)
            return super().repos(username)

    gh["github"] = Slow(users=USERS, social={})
    first = c.post("/api/profiles/k1/github", json={"username": "adax"})
    hide = c.post("/api/profiles/k1/hidden", json={"username": "adab", "hidden": True})
    remove = c.post("/api/profiles/k1/github/remove")
    gate.set()
    wait(c, first.json()["job_id"])
    busy = "Already adding a GitHub to this profile. Wait for it to finish."
    assert (hide.status_code, hide.json()) == (409, {"detail": busy})
    assert (remove.status_code, remove.json()) == (409, {"detail": busy})


def test_confirm_linkedin_must_be_a_possible_one(setup):
    c, *_ = setup
    assert c.post("/api/profiles/k1/linkedin", json={"url": "https://linkedin.com/in/stranger"}).status_code == 422
