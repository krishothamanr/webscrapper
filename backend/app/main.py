import hmac
from functools import lru_cache
from typing import Annotated

import httpx
import openai
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.jobs import BusyError, JobStore
from app.llm import LLM
from app.models import Candidate, CandidatesResponse, Job, LookupRequest, SearchText
from app.pipeline import Sources, build_profile, find_candidates
from app.sources.errors import SourceLimitError, SourceUnavailable
from app.sources.exa import ExaClient
from app.sources.github import GitHubClient
from app.sources.reader import read_page

MAX_PDF = 5 * 1024 * 1024

app = FastAPI(title="Profile Scout API")
jobs = JobStore()


def _same(given: str | None, expected: str) -> bool:
    return hmac.compare_digest((given or "").encode(), expected.encode())


def require_access(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    if settings.origin_secret and not _same(request.headers.get("x-origin-secret"), settings.origin_secret):
        raise HTTPException(403, "Forbidden")
    if not settings.access_code or not _same(request.headers.get("x-access-code"), settings.access_code):
        raise HTTPException(401, "Wrong access code")


@lru_cache
def get_sources() -> Sources:
    settings = get_settings()
    http = httpx.Client(timeout=20)
    return Sources(
        exa=ExaClient(http, settings.exa_api_key),
        github=GitHubClient(http, settings.github_token),
        read_page=lambda url: read_page(url, http),
        llm=LLM(openai.OpenAI(api_key=settings.llm_api_key or "missing", base_url=settings.llm_base_url), settings.llm_model, settings.llm_small_model, settings.llm_reasoning_effort),
    )


def get_jobs() -> JobStore:
    return jobs


Access = Depends(require_access)
SourcesDep = Annotated[Sources, Depends(get_sources)]
JobsDep = Annotated[JobStore, Depends(get_jobs)]


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/check", status_code=204, dependencies=[Access])
def check():
    return Response(status_code=204)


@app.exception_handler(SourceLimitError)
def source_limit(_: Request, e: SourceLimitError):
    return JSONResponse({"detail": f"{e.service} free limit reached. Try again later."}, status_code=429)


@app.exception_handler(SourceUnavailable)
def source_unavailable(_: Request, e: SourceUnavailable):
    return JSONResponse({"detail": f"{e.service} unavailable right now. Try again later."}, status_code=503)


@app.post("/api/parse", dependencies=[Access])
def parse(body: SearchText, s: SourcesDep) -> LookupRequest:
    req = s.llm.parse_query(body.text)
    if not req:
        raise HTTPException(422, "Couldn't spot a name in that. Start with the person's name.")
    return req


@app.post("/api/candidates", dependencies=[Access])
def candidates(req: LookupRequest, s: SourcesDep) -> CandidatesResponse:
    return CandidatesResponse(candidates=find_candidates(req, s))


@app.post("/api/profiles", status_code=202, dependencies=[Access])
def start_profile(
    s: SourcesDep,
    store: JobsDep,
    request: Annotated[str, Form()],
    candidate: Annotated[str, Form()],
    linkedin_pdf: Annotated[UploadFile | None, File()] = None,
):
    try:
        req = LookupRequest.model_validate_json(request)
        cand = Candidate.model_validate_json(candidate)
    except ValidationError as e:
        raise HTTPException(422, e.errors(include_url=False, include_context=False, include_input=False))
    pdf = None
    if linkedin_pdf:
        if linkedin_pdf.content_type != "application/pdf":
            raise HTTPException(400, "LinkedIn upload must be a PDF")
        pdf = linkedin_pdf.file.read(MAX_PDF + 1)
        if len(pdf) > MAX_PDF:
            raise HTTPException(413, "PDF must be 5 MB or smaller")
    try:
        return {"job_id": store.start(lambda on_step: build_profile(cand, req, pdf, s, on_step))}
    except BusyError:
        raise HTTPException(429, "Busy — try again in a minute")


@app.get("/api/profiles/{job_id}", dependencies=[Access])
def get_profile(job_id: str, store: JobsDep) -> Job:
    job = store.get(job_id)
    if not job:
        raise HTTPException(404, "Profile job not found")
    return job
