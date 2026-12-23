import json
import threading
import time

import pytest

import app.main as main
from app.jobs import JobStore
from app.models import Profile
from app.sources.errors import SourceLimitError
from tests.conftest import sign_up
from tests.test_pipeline import FakeExa, FakeGitHub, FakeLLM, sources

H = {}
REQ = {"name": "Ada Lovelace", "github_url": "https://github.com/ada"}
CAND = {"id": "c1", "name": "Ada Lovelace", "github_url": "https://github.com/ada", "why": "Link you provided", "pinned": True}


@pytest.fixture
def client(make_client, mailer):
    c = sign_up(make_client())
    main.app.dependency_overrides[main.get_sources] = lambda: sources(llm=FakeLLM())
    main.app.dependency_overrides[main.get_jobs] = lambda: store
    return c


store = None


@pytest.fixture(autouse=True)
def fresh_store():
    global store
    store = JobStore()
    yield
    store.pool.shutdown(wait=True, cancel_futures=True)


def new_search(client):
    return client.post("/api/candidates", json=REQ).json()["search_id"]


def post_profile(client, pdf=None, search_id=None):
    files = {"linkedin_pdf": pdf} if pdf else None
    data = {"request": json.dumps(REQ), "candidate": json.dumps(CAND), "search_id": search_id or new_search(client)}
    return client.post("/api/profiles", data=data, files=files)


def wait(client, job_id):
    for _ in range(100):
        job = client.get(f"/api/profiles/{job_id}", headers=H).json()
        if job["status"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("job never finished")


def test_candidates_returns_list(client):
    r = client.post("/api/candidates", json=REQ, headers=H)
    assert r.status_code == 200
    assert r.json()["candidates"][0]["from_link"] is True


def test_candidates_requires_login(client):
    client.cookies.clear()
    assert client.post("/api/candidates", json=REQ).status_code == 401


def test_candidates_validates_name(client):
    assert client.post("/api/candidates", json={"name": ""}, headers=H).status_code == 422


def test_candidates_limit_returns_429(client):
    main.app.dependency_overrides[main.get_sources] = lambda: sources(exa=FakeExa(error=SourceLimitError("Exa")), github=FakeGitHub(error=SourceLimitError("GitHub")))
    r = client.post("/api/candidates", json={"name": "Ada Lovelace"}, headers=H)
    assert r.status_code == 429
    assert r.json()["detail"] == "Exa free limit reached. Try again later."


def test_profile_job_completes(client):
    r = post_profile(client)
    assert r.status_code == 202
    job = wait(client, r.json()["job_id"])
    assert job["status"] == "done"
    assert job["profile"]["name"] == "Ada Lovelace"
    assert [s["key"] for s in job["steps"]] == ["github", "linkedin", "portfolio", "links", "summary"]
    assert all(s["state"] in ("done", "skipped") for s in job["steps"])


def test_profiles_requires_login(client):
    search_id = new_search(client)
    client.cookies.clear()
    assert post_profile(client, search_id=search_id).status_code == 401


def test_profiles_needs_own_search(client, make_client, mailer):
    other = sign_up(make_client(), email="bob@hclguvi.com")
    assert post_profile(client, search_id=new_search(other)).status_code == 404
    assert post_profile(client, search_id="not-an-id").status_code == 404


def test_profiles_rejects_non_pdf(client):
    r = post_profile(client, pdf=("cv.txt", b"hello", "text/plain"))
    assert r.status_code == 400
    assert r.json()["detail"] == "Upload must be a PDF"


def test_profiles_rejects_large_pdf(client):
    r = post_profile(client, pdf=("cv.pdf", b"%" * (5 * 1024 * 1024 + 1), "application/pdf"))
    assert r.status_code == 413
    assert r.json()["detail"] == "PDF must be 5 MB or smaller"


def test_profiles_rejects_bad_candidate_json(client):
    r = client.post("/api/profiles", data={"request": json.dumps(REQ), "candidate": "{oops", "search_id": new_search(client)}, headers=H)
    assert r.status_code == 422


def test_third_job_gets_429(client, monkeypatch):
    gate = threading.Event()

    def blocked(c, req, pdf, s, on_step):
        gate.wait(5)
        return Profile(name=c.name)

    monkeypatch.setattr(main, "build_profile", blocked)
    assert post_profile(client).status_code == 202
    assert post_profile(client).status_code == 202
    r = post_profile(client)
    assert r.status_code == 429
    assert r.json()["detail"] == "Busy — try again in a minute"
    gate.set()


def test_unknown_job_404(client):
    assert client.get("/api/profiles/nope", headers=H).status_code == 404


def test_job_error_message_is_generic(client, monkeypatch):
    def explode(*a):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(main, "build_profile", explode)
    job = wait(client, post_profile(client).json()["job_id"])
    assert job["status"] == "error"
    assert job["error"] == "Something went wrong building this profile. Try again."
    assert "secret" not in json.dumps(job)


def test_finished_jobs_expire():
    s = JobStore(ttl_seconds=0)
    first = s.start(lambda on_step: Profile(name="A"), "u")
    for _ in range(100):
        if s.get(first, "u").status == "done":
            break
        time.sleep(0.01)
    time.sleep(0.01)
    s.start(lambda on_step: Profile(name="B"), "u")
    assert s.get(first, "u") is None
    s.pool.shutdown(wait=True)


def test_sources_build_without_keys(monkeypatch):
    from app.config import Settings

    monkeypatch.setattr(main, "get_settings", lambda: Settings(_env_file=None))
    main.get_sources.cache_clear()
    try:
        assert main.get_sources().llm is not None
    finally:
        main.get_sources.cache_clear()


def test_parse_returns_request(client):
    r = client.post("/api/parse", json={"text": "Ada Lovelace at Analytical Engines"}, headers=H)
    assert r.status_code == 200
    assert r.json()["name"] == "Ada Lovelace"


def test_parse_requires_login(client):
    client.cookies.clear()
    assert client.post("/api/parse", json={"text": "Ada Lovelace"}).status_code == 401


def test_parse_without_name_is_422(client):
    main.app.dependency_overrides[main.get_sources] = lambda: sources(llm=FakeLLM(parsed=None))
    r = client.post("/api/parse", json={"text": "someone at zoho"}, headers=H)
    assert r.status_code == 422
    assert r.json()["detail"] == "Couldn't spot a name, email or profile link in that."


def test_document_upload_builds_profile_without_search(client):
    from tests.test_linkedin_pdf import make_pdf
    pdf = make_pdf("Ada Lovelace. linkedin.com/in/ada github.com/ada Experience Software Engineer at Infosys")
    r = client.post("/api/documents", files={"document": ("cv.pdf", pdf, "application/pdf")}, headers=H)
    assert r.status_code == 202
    job = wait(client, r.json()["job_id"])
    assert job["status"] == "done" and job["profile"]["linkedin_url"] == "https://linkedin.com/in/ada"


def test_document_upload_rejects_unreadable_pdf(client):
    from tests.test_linkedin_pdf import make_pdf
    r = client.post("/api/documents", files={"document": ("cv.pdf", make_pdf(), "application/pdf")}, headers=H)
    assert r.status_code == 400 and "Search by name instead" in r.json()["detail"]


def test_document_upload_needs_login(client):
    client.cookies.clear()
    r = client.post("/api/documents", files={"document": ("cv.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 401


def test_jobs_are_private_to_their_owner(client, make_client, mailer):
    job_id = post_profile(client).json()["job_id"]
    other = sign_up(make_client(), email="bob@hclguvi.com")
    assert other.get(f"/api/profiles/{job_id}").status_code == 404
    assert wait(client, job_id)["status"] == "done"


def test_failed_pdf_lookup_leaves_no_history(client, monkeypatch):
    from tests.test_linkedin_pdf import make_pdf

    def boom(*a, **k):
        raise RuntimeError("secret")
    monkeypatch.setattr(main, "build_profile", boom)
    job_id = client.post("/api/documents", files={"document": ("cv.pdf", make_pdf("Ada Lovelace. linkedin.com/in/ada github.com/ada Experience Software Engineer at Infosys"), "application/pdf")}).json()["job_id"]
    assert wait(client, job_id)["status"] == "error"
    assert client.get("/api/history").json() == []


def test_candidates_email_without_match_404(client):
    from tests.test_pipeline import FakeGitHub, FakeGoogle
    main.app.dependency_overrides[main.get_sources] = lambda: sources(github=FakeGitHub(users={}, social={}), google=FakeGoogle(hits=[]))
    r = client.post("/api/candidates", json={"email": "nobody@x.co"}, headers=H)
    assert r.status_code == 404
    assert r.json()["detail"] == "No one found with this email. Add their name or college to search more widely."


def test_candidates_bad_github_link_422(client):
    from tests.test_pipeline import FakeGitHub
    main.app.dependency_overrides[main.get_sources] = lambda: sources(github=FakeGitHub(users={}, social={}))
    r = client.post("/api/candidates", json={"github_url": "https://github.com/nobody-here"}, headers=H)
    assert r.status_code == 422
    assert r.json()["detail"] == "Couldn't find that GitHub account. Check it, or search by name."
