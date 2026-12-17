"""Typed browser boundaries and opt-in Playwright tests on a real loopback site."""
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from backend.browser.commands import browser_url, route_browser
from backend.core.orchestrator import Orchestrator
from test_windows_integration import backend


@pytest.mark.parametrize("text,kind,value", [
    ("Can I just open some Chrome tab?", "new", "https://www.google.com/"),
    ("Open my learning, sorry, open learning.cscpp.com", "open", "https://learning.cscpp.com"),
    ("Please open example dot org.", "open", "https://example.org"),
    ("Open YouTube", "open", "https://www.youtube.com"),
    ("Visit example.org/Case", "open", "https://example.org/Case"),
    ("Play Imagine by John Lennon on YouTube.", "play", "Imagine by John Lennon"),
])
def test_natural_browser(text, kind, value):
    action = route_browser(text)
    assert (action.kind, action.value) == (kind, value)


def test_browser_grammar_stays_separate_from_uia_and_reasoning():
    assert route_browser("Open Chrome and search for AI news") is None
    assert route_browser("Ask about a browser") is None
    assert route_browser("Browser read.").kind == "read"
    assert route_browser("Browser switch to tab 2.").tab == 2
    assert route_browser("Browser fill search with café?").value == "café?"
    with pytest.raises(ValueError):
        route_browser("Browser execute JavaScript")


@pytest.mark.parametrize("url", [
    "file:///C:/test.txt", "javascript:alert(1)", "https://name:secret@example.org",
    "https://example.org:99999", "https://example.org/a b", "https://example.org\\account",
])
def test_url_boundary(url):
    with pytest.raises(ValueError):
        browser_url(url)


def test_rejected_url_never_starts_browser(tmp_path, monkeypatch):
    orchestrator = Orchestrator(tmp_path)

    async def blocked():
        pytest.fail("Unexpected browser launch.")

    monkeypatch.setattr(orchestrator.browser, "start", blocked)
    result = asyncio.run(orchestrator.execute("Browser open file:///C:/example.txt"))
    assert result["status"] == "failed"


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("NEXUS_BROWSER_HEADLESS", "0" if os.getenv("NEXUS_TEST_BROWSER_HEADED") == "1" else "1")
    searches = []
    slow_started = Event()
    slow_release = Event()

    class Handler(BaseHTTPRequestHandler):
        def handle(self):
            try:
                super().handle()
            except ConnectionError:
                pass

        def do_GET(self):
            path = urlsplit(self.path)
            if path.path == "/slow":
                slow_started.set()
                slow_release.wait(15)
            if path.path == "/bad":
                self.send_error(404)
                return
            if path.path == "/redirect":
                self.send_response(302)
                self.send_header("Location", "/second")
                self.end_headers()
                return
            if path.path == "/empty":
                title, body = "Title only", ""
            elif path.path == "/second":
                title, body = "Second", "<main>Second page verified.</main>"
            elif path.path == "/search":
                searches.extend(parse_qs(path.query).get("q", []))
                title, body = "Search Results", "<main>Search results fixture.</main>"
            elif path.path == "/session":
                if "nexus_fixture_session=ready" not in self.headers.get("Cookie", ""):
                    self.send_error(401)
                    return
                title, body = "Session Fixture", "<main>The browser retained the fixture session.</main>"
            else:
                title, body = "Fixture Home", """
                <main hidden>Hidden fixture content.</main>
                <main>Visible fixture. <a href="/second">Second page</a>
                <a href="/second">Duplicate</a><a href="/redirect">Duplicate</a>
                <form method="get" action="/search"><input type="search" name="q"></form>
                <input type="password" value="private-fixture-value"></main>
                """
            page = f"<!doctype html><meta charset='utf-8'><title>{title}</title>{body}".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            if path.path == "/":
                self.send_header("Set-Cookie", "nexus_fixture_session=ready; Max-Age=3600; HttpOnly; Path=/")
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", searches, slow_started, slow_release
        finally:
            slow_release.set()
            server.shutdown()
            thread.join()


@pytest.mark.skipif(os.getenv("NEXUS_TEST_BROWSER") != "1", reason="requires Playwright and Chrome")
def test_live_browser_workflow(site, backend):
    url, searches, _, _ = site
    request, _ = backend

    def run(command, status="completed"):
        result = request("/commands", {"command": command})
        print(command.split(" http", 1)[0], result["status"], result.get("duration_ms"), "ms")
        assert result["status"] == status, result
        return result

    try:
        assert run("Browser tabs")["data"]["browser_tabs"] == []
        assert "visible" in run(f"Open {url}/empty", "failed")["message"]
        assert run(f"Visit {url}")["data"]["browser_title"] == "Fixture Home"
        assert run(f"Browser open {url}")["data"]["browser_title"] == "Fixture Home"
        text = run("Browser read")["data"]["browser_text"]
        assert "Visible fixture" in text and "private-fixture-value" not in text
        assert "Hidden fixture content" not in text
        if os.getenv("NEXUS_TEST_OLLAMA") == "1":
            summary = run("Browser summarize")
            assert summary["data"]["browser_title"] == "Fixture Home" and summary["data"]["model"]
            assert summary["message"] and "browser_text" not in summary["data"]
        if os.getenv("NEXUS_TEST_VOICE") == "1":
            from tempfile import TemporaryDirectory

            with TemporaryDirectory() as directory:
                speech = Path(directory) / "browser-read.wav"
                fixture = Path(__file__).with_name("make_voice_fixture.ps1")
                shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
                subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-File", str(fixture),
                                "-Text", "Browser read this page.", "-OutputPath", str(speech)], check=True, timeout=30)
                voice = request("/voice/commands", speech.read_bytes(), content_type="audio/wav")
                assert voice["status"] == "completed" and voice["tool"] == "browser", voice
                assert voice.get("audio") and "Visible fixture" in voice["data"]["browser_text"]
        assert "Second page" in run("Browser links")["data"]["browser_links"]
        run("Browser follow Duplicate", "failed")
        assert run("Could you click on the Second page link please?")["data"]["browser_title"] == "Second"
        assert run("Browser back")["data"]["browser_title"] == "Fixture Home"
        run("Browser fill search with Nexus & café")
        result = run("Browser submit search")
        assert result["data"]["browser_title"] == "Search Results"
        assert "?" not in result["data"]["browser_url"]
        assert searches == ["Nexus & café"]
        assert run(f"Browser new tab {url}/redirect")["data"]["browser_title"] == "Second"
        assert len(run("Browser tabs")["data"]["browser_tabs"]) == 2
        assert run("Browser switch to tab 1")["data"]["browser_title"] == "Search Results"
        screenshot = Path(run("Browser screenshot")["data"]["path"])
        assert screenshot.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        screenshot.unlink()
        run("Would you mind closing this tab for me?")
        assert len(run("Browser tabs")["data"]["browser_tabs"]) == 1
        assert "404" in run(f"Browser open {url}/bad", "failed")["message"]
    finally:
        run("Browser end")
    assert run("Browser tabs")["data"]["browser_tabs"] == []
    try:
        assert run(f"Browser open {url}/session")["data"]["browser_title"] == "Session Fixture"
    finally:
        run("Browser end")


@pytest.mark.skipif(os.getenv("NEXUS_TEST_BROWSER") != "1", reason="requires Playwright and Chrome")
def test_live_cancel_pending_navigation(site, tmp_path):
    url, _, started, release = site

    async def run():
        orchestrator = Orchestrator(tmp_path)
        action = asyncio.create_task(orchestrator.execute(f"Browser open {url}/slow"))
        try:
            assert await asyncio.to_thread(started.wait, 22)
            action.cancel()
            with pytest.raises(asyncio.CancelledError):
                await action
            assert orchestrator.browser.context is None and orchestrator.browser.manager is None
            tabs = await orchestrator.execute("Browser tabs")
            assert tabs["data"]["browser_tabs"] == []
        finally:
            release.set()
            if not action.done():
                action.cancel()
                await asyncio.gather(action, return_exceptions=True)
            await orchestrator.browser.close()

    asyncio.run(run())

