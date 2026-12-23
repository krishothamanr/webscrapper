import pytest

import app.main as main
from app.history import label_for
from app.models import LookupRequest
from app.jobs import JobStore
from tests.conftest import sign_up
from tests.test_api import REQ, post_profile, wait
from tests.test_pipeline import FakeLLM, sources


@pytest.fixture
def client(make_client, mailer):
    c = sign_up(make_client())
    store = JobStore()
    main.app.dependency_overrides[main.get_sources] = lambda: sources(llm=FakeLLM())
    main.app.dependency_overrides[main.get_jobs] = lambda: store
    yield c
    store.pool.shutdown(wait=True, cancel_futures=True)


@pytest.fixture
def bob(make_client, mailer):
    return sign_up(make_client(), email="bob@hclguvi.com")


def built(client):
    r = post_profile(client).json()
    assert wait(client, r["job_id"])["status"] == "done"
    return r


def test_search_and_its_profiles_land_in_history(client):
    r = built(client)
    [entry] = client.get("/api/history").json()
    assert entry["id"] == r["search_id"]
    assert entry["label"] == "Ada Lovelace"
    assert entry["profiles"] == [{"key": r["key"], "name": "Ada Lovelace"}]
    detail = client.get(f"/api/history/{r['search_id']}").json()
    assert detail["profiles"][0]["profile"]["name"] == "Ada Lovelace"


def test_newest_search_first(client):
    client.post("/api/candidates", json=REQ)
    client.post("/api/candidates", json={**REQ, "name": "Grace Hopper"})
    assert [e["label"] for e in client.get("/api/history").json()] == ["Grace Hopper", "Ada Lovelace"]


def test_pdf_lookup_labelled_from_pdf(client):
    from tests.test_linkedin_pdf import make_pdf
    pdf = make_pdf("Ada Lovelace. linkedin.com/in/ada Experience Software Engineer at Infosys")
    r = client.post("/api/documents", files={"document": ("cv.pdf", pdf, "application/pdf")}).json()
    wait(client, r["job_id"])
    [entry] = client.get("/api/history").json()
    assert entry["label"].startswith("From PDF: ")


def test_history_is_private(client, bob):
    r = built(client)
    assert bob.get("/api/history").json() == []
    assert bob.get(f"/api/history/{r['search_id']}").status_code == 404
    assert bob.delete(f"/api/history/{r['search_id']}").status_code == 404
    assert len(client.get("/api/history").json()) == 1


def test_delete_history(client):
    r = built(client)
    assert client.delete(f"/api/history/{r['search_id']}").status_code == 204
    assert client.get("/api/history").json() == []
    assert client.get(f"/api/history/{r['search_id']}").status_code == 404


def test_bad_ids_are_404(client):
    assert client.get("/api/history/zzz").status_code == 404
    assert client.get("/api/pins/zzz").status_code == 404


def test_pin_keeps_a_copy_after_history_is_deleted(client):
    r = built(client)
    pin = client.post("/api/pins", json={"search_id": r["search_id"], "key": r["key"]})
    assert pin.status_code == 201
    client.delete(f"/api/history/{r['search_id']}")
    assert client.get(f"/api/pins/{pin.json()['id']}").json()["profile"]["name"] == "Ada Lovelace"


def test_pinning_twice_keeps_one_pin(client):
    r = built(client)
    body = {"search_id": r["search_id"], "key": r["key"]}
    assert client.post("/api/pins", json=body).json()["id"] == client.post("/api/pins", json=body).json()["id"]
    assert len(client.get("/api/pins").json()) == 1


def test_cannot_pin_someone_elses_profile(client, bob):
    r = built(client)
    assert bob.post("/api/pins", json={"search_id": r["search_id"], "key": r["key"]}).status_code == 404


def test_note_edit_and_unpin(client, bob):
    r = built(client)
    pin_id = client.post("/api/pins", json={"search_id": r["search_id"], "key": r["key"]}).json()["id"]
    assert bob.patch(f"/api/pins/{pin_id}", json={"note": "hack"}).status_code == 404
    assert bob.delete(f"/api/pins/{pin_id}").status_code == 404
    assert client.patch(f"/api/pins/{pin_id}", json={"note": "Pitch the DSA course"}).json()["note"] == "Pitch the DSA course"
    assert client.get("/api/pins").json()[0]["note"] == "Pitch the DSA course"
    assert client.patch(f"/api/pins/{pin_id}", json={"note": "x" * 2001}).status_code == 422
    assert client.delete(f"/api/pins/{pin_id}").status_code == 204
    assert client.get("/api/pins").json() == []


def test_history_needs_login(client):
    client.cookies.clear()
    assert client.get("/api/history").status_code == 401
    assert client.get("/api/pins").status_code == 401


def test_label_for_falls_back():
    assert label_for(LookupRequest(name="Ada", company="Zoho")) == "Ada, Zoho"
    assert label_for(LookupRequest(email="a@b.co")) == "a@b.co"
    assert label_for(LookupRequest(github_url="https://github.com/x")) == "https://github.com/x"
