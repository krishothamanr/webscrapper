import ipaddress
import json
import socket
import subprocess
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup


def _agent_reach(url: str, run, timeout: float) -> str | None:
    try:
        out = run(["agent-reach", "read", url], capture_output=True, text=True, encoding="utf-8", timeout=timeout)
        data = json.loads(out.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None
    if out.returncode != 0 or not data.get("ok") or not data.get("items"):
        return None
    return data["items"][0].get("text") or None


def _is_public(url: str) -> bool:
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return False
        infos = socket.getaddrinfo(parts.hostname, parts.port)
        return all(ipaddress.ip_address(info[4][0]).is_global for info in infos)
    except (OSError, ValueError):
        return False


def fetch_page(url: str, http: httpx.Client) -> str | None:
    for _ in range(4):
        if not _is_public(url):
            return None
        try:
            r = http.get(url, follow_redirects=False)
        except httpx.HTTPError:
            return None
        if r.is_redirect:
            url = urljoin(url, r.headers["location"])
            continue
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            return None
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        links = [urljoin(url, a["href"]) for a in soup.find_all("a", href=True)]
        return "\n".join([soup.get_text(" ", strip=True), *links])
    return None


def read_page(url: str, http: httpx.Client, run=subprocess.run, timeout: float = 60) -> str | None:
    if urlsplit(url).scheme not in ("http", "https"):
        return None
    return _agent_reach(url, run, timeout) or fetch_page(url, http)
