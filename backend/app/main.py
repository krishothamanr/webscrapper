import hmac
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response

from app.config import Settings, get_settings

app = FastAPI(title="Profile Scout API")


def _same(given: str | None, expected: str) -> bool:
    return hmac.compare_digest((given or "").encode(), expected.encode())


def require_access(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
    if settings.origin_secret and not _same(request.headers.get("x-origin-secret"), settings.origin_secret):
        raise HTTPException(403, "Forbidden")
    if not settings.access_code or not _same(request.headers.get("x-access-code"), settings.access_code):
        raise HTTPException(401, "Wrong access code")


Access = Depends(require_access)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/check", status_code=204, dependencies=[Access])
def check():
    return Response(status_code=204)
