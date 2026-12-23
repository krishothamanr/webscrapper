import logging
import threading
from functools import lru_cache
from typing import Annotated

import httpx
import openai
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError

from app import auth, history
from app.auth import DB, User, guard
from app.config import get_settings
from app.jobs import BusyError, JobStore
from app.llm import LLM
from app.models import Candidate, CandidatesResponse, Job, LookupRequest, Profile, SearchText
from app.photos import fetch_photo
from app.link_search import LinkError
from app.pipeline import CONFIRM_LINKEDIN_STEPS, CONFIRM_STEPS, add_linkedin, NoEmailMatch, Sources, add_github, github_conflict, build_profile, candidate_from_document, find_candidates
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import ExaClient
from app.sources.github import GitHubClient
from app.sources.google import GoogleClient
from app.sources.linkedin_pdf import pdf_text
from app.sources.reader import read_page

MAX_PDF = 5 * 1024 * 1024
PDF_LABEL = "From PDF"

app = FastAPI(title="Profile Scout API")
app.include_router(auth.router)
app.include_router(history.router)
jobs = JobStore()

@lru_cache
def get_sources() -> Sources:
    settings = get_settings()
    http = httpx.Client(timeout=20)
    return Sources(
        exa=ExaClient(http, settings.exa_api_key),
        github=GitHubClient(http, settings.github_token),
        read_page=lambda url: read_page(url, http),
        llm=LLM(openai.OpenAI(api_key=settings.llm_api_key or "missing", base_url=settings.llm_base_url), settings.llm_model, settings.llm_small_model, settings.llm_reasoning_effort),
        google=GoogleClient(http, settings.serper_api_key) if settings.serper_api_key else None,
    )


def get_jobs() -> JobStore:
    return jobs


@lru_cache
def get_photo_http() -> httpx.Client:
    return httpx.Client(timeout=10)


Access = Depends(guard)
SourcesDep = Annotated[Sources, Depends(get_sources)]
JobsDep = Annotated[JobStore, Depends(get_jobs)]


@app.get("/api/health")
def health():
    return {"ok": True}


@app.exception_handler(SourceLimitError)
def source_limit(_: Request, e: SourceLimitError):
    return JSONResponse({"detail": f"{e.service} free limit reached. Try again later."}, status_code=429)


@app.exception_handler(LinkError)
def link_error(_: Request, e: LinkError):
    detail = "Couldn't find that GitHub account. Check it, or search by name." if e.kind == "GitHub" else "Couldn't open that LinkedIn link. Check it, or search by name."
    return JSONResponse({"detail": detail}, status_code=422)


@app.exception_handler(NoEmailMatch)
def no_email_match(_: Request, e: NoEmailMatch):
    return JSONResponse({"detail": "No one found with this email. Add their name or college to search more widely."}, status_code=404)


@app.exception_handler(SourceUnavailable)
def source_unavailable(_: Request, e: SourceUnavailable):
    logging.getLogger("uvicorn.error").warning("%s", e)
    return JSONResponse({"detail": f"{e.service} unavailable right now. Try again later."}, status_code=503)


@app.get("/api/photo", dependencies=[Access])
def photo(url: str, _: User, http: Annotated[httpx.Client, Depends(get_photo_http)]) -> Response:
    got = fetch_photo(http, url)
    if not got:
        raise HTTPException(404, "No photo")
    body, kind = got
    return Response(body, media_type=kind, headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


@app.post("/api/parse", dependencies=[Access])
def parse(body: SearchText, s: SourcesDep, _: User) -> LookupRequest:
    req = s.llm.parse_query(body.text)
    if not req:
        raise HTTPException(422, "Couldn't spot a name, email or profile link in that.")
    return req


@app.post("/api/candidates", dependencies=[Access])
def candidates(req: LookupRequest, s: SourcesDep, user: User, db: DB) -> CandidatesResponse:
    found = find_candidates(req, s)
    return CandidatesResponse(candidates=found, search_id=history.new_search(db, user["_id"], history.label_for(req), req))


@app.post("/api/profiles", status_code=202, dependencies=[Access])
def start_profile(
    s: SourcesDep,
    store: JobsDep,
    user: User,
    db: DB,
    request: Annotated[str, Form()],
    candidate: Annotated[str, Form()],
    search_id: Annotated[str, Form(max_length=24)],
    linkedin_pdf: Annotated[UploadFile | None, File()] = None,
):
    try:
        req = LookupRequest.model_validate_json(request)
        cand = Candidate.model_validate_json(candidate)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False, include_input=False))
    if not history.owns_search(db, user["_id"], search_id):
        raise HTTPException(404, "Search not found")
    pdf = _read_pdf(linkedin_pdf) if linkedin_pdf else None
    return _start(store, user, db, search_id, lambda on_step: build_profile(cand, req, pdf, s, on_step))


@app.post("/api/documents", status_code=202, dependencies=[Access])
def start_document(s: SourcesDep, store: JobsDep, user: User, db: DB, document: Annotated[UploadFile, File()]):
    pdf = _read_pdf(document)
    if not (text := pdf_text(pdf)):
        raise HTTPException(400, "Couldn't read text from this PDF. Search by name instead.")
    cand, req = candidate_from_document(text)
    return _start(store, user, db, history.unsaved_search_id(), lambda on_step: build_profile(cand, req, pdf, s, on_step, from_document=True), PDF_LABEL)


def _read_pdf(upload: UploadFile) -> bytes:
    if upload.content_type != "application/pdf":
        raise HTTPException(400, "Upload must be a PDF")
    pdf = upload.file.read(MAX_PDF + 1)
    if len(pdf) > MAX_PDF:
        raise HTTPException(413, "PDF must be 5 MB or smaller")
    return pdf


def _start(store: JobStore, user: dict, db, search_id: str, build, label_prefix: str | None = None) -> dict:
    key = history.new_key()

    def work(on_step):
        profile = build(on_step)
        label = f"{label_prefix}: {profile.name}" if label_prefix else None
        history.save_profile(db, user["_id"], search_id, key, profile, label)
        return profile

    try:
        return {"job_id": store.start(work, user["_id"]), "search_id": search_id, "key": key}
    except BusyError:
        raise HTTPException(429, "Busy — try again in a minute")


@app.get("/api/profiles/{job_id}", dependencies=[Access])
def get_profile(job_id: str, store: JobsDep, user: User) -> Job:
    job = store.get(job_id, user["_id"])
    if not job:
        raise HTTPException(404, "Profile job not found")
    return job


CONFIRM_FAILED = "Couldn't read GitHub right now. Try again later."
STILL_CONFIRMING = "Already adding a GitHub to this profile. Wait for it to finish."
_confirming: set[str] = set()
_confirming_lock = threading.Lock()


class GitHubChoice(BaseModel):
    username: str = Field(min_length=1, max_length=39)
    force: bool = False


class HiddenChoice(BaseModel):
    username: str = Field(min_length=1, max_length=39)
    hidden: bool


def _copies(db, user: dict, key: str) -> history.Copies:
    if not (copies := history.find_copies(db, user["_id"], key)):
        raise HTTPException(404, "Profile not found")
    return copies


def _busy() -> JSONResponse:
    return JSONResponse({"detail": "busy"}, status_code=409)


@app.post("/api/profiles/{key}/github", status_code=202, dependencies=[Access])
def confirm_github(key: str, body: GitHubChoice, s: SourcesDep, store: JobsDep, user: User, db: DB):
    copies = _copies(db, user, key)
    profile = Profile.model_validate(copies.profile)
    username = next((g.username for g in profile.possible_github if g.username.casefold() == body.username.casefold()), None)
    if not username:
        raise HTTPException(422, "That GitHub isn't one of the possible accounts")
    with _confirming_lock:
        if key in _confirming:
            return _busy()
        _confirming.add(key)
    started = False
    try:
        if not body.force and (other := github_conflict(profile, username, s)):
            return JSONResponse({"detail": "conflict", "linkedin_url": other}, status_code=409)
        try:
            req = LookupRequest.model_validate(copies.request) if copies.request else None
        except ValidationError:
            req = None

        def work(on_step):
            try:
                new = add_github(profile, username, req, s, on_step)
                history.write_copies(db, user["_id"], key, new.model_dump(mode="json"), before=copies.profile)
                return new
            finally:
                _confirming.discard(key)

        try:
            job_id = store.start(work, user["_id"], CONFIRM_STEPS, error=CONFIRM_FAILED)
        except BusyError:
            raise HTTPException(429, "Busy — try again in a minute")
        started = True
        return {"job_id": job_id}
    finally:
        if not started:
            _confirming.discard(key)


@app.post("/api/profiles/{key}/github/remove", dependencies=[Access])
def remove_github(key: str, user: User, db: DB) -> dict:
    copies = _copies(db, user, key)
    if key in _confirming:
        raise HTTPException(409, STILL_CONFIRMING)
    if not copies.before:
        raise HTTPException(404, "Nothing to remove")
    history.write_copies(db, user["_id"], key, copies.before, before=None)
    return copies.before


@app.post("/api/profiles/{key}/hidden", dependencies=[Access])
def hide_github(key: str, body: HiddenChoice, user: User, db: DB) -> dict:
    copies = _copies(db, user, key)
    if key in _confirming:
        raise HTTPException(409, STILL_CONFIRMING)
    profile = Profile.model_validate(copies.profile)
    known = {g.username for g in profile.possible_github} | set(profile.hidden_github)
    if body.username not in known:
        raise HTTPException(422, "That GitHub isn't one of the possible accounts")
    hidden = [u for u in profile.hidden_github if u != body.username] + ([body.username] if body.hidden else [])
    updated = {**copies.profile, "hidden_github": hidden}
    history.write_copies(db, user["_id"], key, updated)
    return updated


LINKEDIN_FAILED = "Couldn't read LinkedIn right now. Try again later."
STILL_CONFIRMING_LINKEDIN = "Already adding a LinkedIn to this profile. Wait for it to finish."


class LinkedInChoice(BaseModel):
    url: str = Field(min_length=1, max_length=300)


@app.post("/api/profiles/{key}/linkedin", status_code=202, dependencies=[Access])
def confirm_linkedin(key: str, body: LinkedInChoice, s: SourcesDep, store: JobsDep, user: User, db: DB):
    copies = _copies(db, user, key)
    profile = Profile.model_validate(copies.profile)
    if profile.linkedin_url or body.url not in {x.url for x in profile.possible_linkedin}:
        raise HTTPException(422, "That LinkedIn isn't one of the possible profiles")
    with _confirming_lock:
        if key in _confirming:
            raise HTTPException(409, STILL_CONFIRMING_LINKEDIN)
        _confirming.add(key)

    def work(on_step):
        try:
            new = add_linkedin(profile, body.url, s, on_step)
            history.write_copies(db, user["_id"], key, new.model_dump(mode="json"))
            return new
        finally:
            _confirming.discard(key)

    try:
        return {"job_id": store.start(work, user["_id"], CONFIRM_LINKEDIN_STEPS, error=LINKEDIN_FAILED)}
    except BusyError:
        _confirming.discard(key)
        raise HTTPException(429, "Busy — try again in a minute")
