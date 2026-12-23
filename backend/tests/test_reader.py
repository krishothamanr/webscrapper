import json
import subprocess

import httpx

from app.sources.reader import fetch_page, read_page

PUBLIC = "http://93.184.215.14"
HTML = '<html><head><style>x{}</style></head><body><h1>Ada Lovelace</h1><script>evil()</script><a href="/cv">CV</a><a href="https://leetcode.com/u/ada">LC</a></body></html>'


def fake_run(stdout="", code=0, exc=None):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if exc:
            raise exc
        return subprocess.CompletedProcess(cmd, code, stdout=stdout, stderr="")

    return run, calls


def http(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def never(req):
    raise AssertionError(f"unexpected request {req.url}")


def html_ok(req):
    return httpx.Response(200, text=HTML, headers={"content-type": "text/html; charset=utf-8"})


def test_read_page_ok():
    run, calls = fake_run(json.dumps({"ok": True, "items": [{"text": "Hello"}]}))
    assert read_page(PUBLIC, http(never), run=run) == "Hello"
    assert calls == [["agent-reach", "read", PUBLIC]]


def test_read_page_error_json_falls_back_to_none_without_page():
    run, _ = fake_run(json.dumps({"ok": False, "error": {"code": "X"}}))
    assert read_page(PUBLIC, http(lambda r: httpx.Response(404)), run=run) is None


def test_read_page_timeout():
    run, _ = fake_run(exc=subprocess.TimeoutExpired("agent-reach", 60))
    assert read_page(PUBLIC, http(lambda r: httpx.Response(500)), run=run) is None


def test_read_page_rejects_non_http():
    run, calls = fake_run(json.dumps({"ok": True, "items": [{"text": "x"}]}))
    assert read_page("--help", http(never), run=run) is None
    assert read_page("file:///etc/passwd", http(never), run=run) is None
    assert calls == []


def test_read_page_falls_back_to_beautifulsoup():
    run, _ = fake_run("not json", code=1)
    text = read_page(PUBLIC, http(html_ok), run=run)
    assert "Ada Lovelace" in text
    assert "evil" not in text
    assert f"{PUBLIC}/cv" in text
    assert "https://leetcode.com/u/ada" in text


def test_fetch_page_blocks_private_hosts():
    for url in ["http://127.0.0.1/", "http://10.0.0.5/", "http://169.254.169.254/latest", "http://[::1]/"]:
        assert fetch_page(url, http(never)) is None


def test_fetch_page_blocks_redirect_to_private_host():
    def handler(req):
        return httpx.Response(302, headers={"location": "http://10.0.0.1/admin"})

    assert fetch_page(PUBLIC, http(handler)) is None


def test_fetch_page_ignores_non_html():
    assert fetch_page(PUBLIC, http(lambda r: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}))) is None


def test_read_page_never_sends_private_addresses_to_any_reader():
    run, calls = fake_run(json.dumps({"ok": True, "items": [{"text": "secret"}]}))
    for url in ("http://127.0.0.1:8000/api", "http://localhost/x", "http://169.254.169.254/latest/meta-data", "http://10.0.0.5"):
        assert read_page(url, http(never), run=run) is None
    assert calls == []
