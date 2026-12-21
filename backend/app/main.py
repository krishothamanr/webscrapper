import logging
from functools import lru_cache
from typing import Annotated

import httpx
import openai
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from app import auth, history
from app.auth import DB, User, guard
from app.config import get_settings
from app.jobs import BusyError, JobStore
from app.llm import LLM
from app.models import Candidate, CandidatesResponse, Job, LookupRequest, SearchText
from app.photos import fetch_photo
from app.pipeline import Sources, build_profile, candidate_from_document, find_candidates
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
        raise HTTPException(422, "Couldn't spot a name in that. Start with the person's name.")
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
