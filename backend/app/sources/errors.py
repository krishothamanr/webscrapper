import httpx


class SourceLimitError(Exception):
    def __init__(self, service: str):
        super().__init__(f"{service} free limit reached")
        self.service = service


class SourceUnavailable(Exception):
    def __init__(self, service: str, detail: str):
        super().__init__(f"{service} unavailable: {detail}")
        self.service = service


def send(service: str, http: httpx.Client, method: str, url: str, **kw) -> httpx.Response:
    try:
        r = http.request(method, url, **kw)
    except httpx.HTTPError as e:
        raise SourceUnavailable(service, str(e)) from e
    if r.status_code == 429 or (r.status_code == 403 and r.headers.get("x-ratelimit-remaining") == "0"):
        raise SourceLimitError(service)
    if r.status_code >= 400 and r.status_code != 404:
        raise SourceUnavailable(service, f"HTTP {r.status_code}")
    return r
