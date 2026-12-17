"""Mocked recovery and live Windows UI Automation tests."""
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

import psutil
import pytest

from backend.commands.router import route_local_intent
from backend.windows.controller import ComputerController
from backend.windows.uia import Operation, Selector, TreeBudget, WindowIdentity
from test_windows_integration import backend


def test_payload_is_literal():
    action = route_local_intent("Open Notepad and write Hello, café — 日本語?")
    assert action.tool == "notepad_write"
    assert action.text == "Hello, café — 日本語?"
    assert route_local_intent("open notepad and write a\nopen chrome") is None
    assert route_local_intent("open chrome and search for café?").text == "café?"
    assert route_local_intent("Open Notepad and write   Hello  ").text == "  Hello  "


def test_uncertain_acknowledgement_is_observed_and_never_replayed(tmp_path, monkeypatch):
    controller = ComputerController(tmp_path)
    target = WindowIdentity(window=123, pid=456, stamp="1")
    calls = []

    async def call(handle, request, timeout=8):
        calls.append(request["operation"])
        if request["operation"] == "inspect":
            return {"pid": 456, "stamp": "1"}
        raise TimeoutError

    monkeypatch.setattr(controller, "_uia", call)
    result = asyncio.run(controller.interact(target, Operation(operation="invoke", selector=Selector(name="Apply"))))
    assert calls == ["invoke", "inspect"]
    assert result["status"] == "unverified" and result["target_observed"]
    assert result["retry"] == "suppressed"


def test_cancellation_does_not_retry(tmp_path, monkeypatch):
    controller = ComputerController(tmp_path)
    target = WindowIdentity(window=123, pid=456, stamp="1")
    calls = []

    async def call(handle, request, timeout=8):
        calls.append(request["operation"])
        raise asyncio.CancelledError

    monkeypatch.setattr(controller, "_uia", call)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(controller.interact(target, Operation(operation="invoke", selector=Selector(name="Apply"))))
    assert calls == ["invoke"]


def test_confirmed_pre_action_failure_can_refresh_once(tmp_path, monkeypatch):
    controller = ComputerController(tmp_path)
    target = WindowIdentity(window=123, pid=456, stamp="1")
    replies = iter([
        {"status": "failed", "stage": "lookup", "issued": False, "message": "Control was not found."},
        {"status": "verified", "issued": True},
    ])

    async def call(*args, **kwargs):
        return next(replies)

    monkeypatch.setattr(controller, "_uia", call)
    result = asyncio.run(controller.interact(target, Operation(operation="invoke", selector=Selector(name="Apply"))))
    assert result == {"status": "verified", "issued": True, "retry": "refreshed_unissued_lookup"}


def test_worker_ipc_has_hard_timeout(tmp_path):
    controller = ComputerController(tmp_path)
    with pytest.raises(TimeoutError):
        asyncio.run(controller._invoke([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.15))


desktop = pytest.mark.skipif(os.getenv("NEXUS_TEST_UIA") != "1", reason="requires an interactive Windows desktop")


@pytest.fixture
def uia_fixture():
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("uia_fixture.ps1")
    with subprocess.Popen([str(shell), "-NoProfile", "-STA", "-File", str(script)],
                          stdout=subprocess.PIPE, text=True, creationflags=subprocess.CREATE_NO_WINDOW) as child:
        try:
            handle = int(child.stdout.readline())
            yield {"handle": handle, "pid": child.pid}
        finally:
            child.terminate()
            child.wait(timeout=5)


@desktop
def test_live_window_tree_and_native_patterns(uia_fixture, tmp_path):
    async def exercise():
        controller = ComputerController(tmp_path)
        window = controller.identify_window(uia_fixture)
        timings = []
        for _ in range(5):
            start = perf_counter()
            observed = await controller.read_tree(window)
            if observed.get("truncated") or observed.get("status") == "failed":
                continue
            tree = observed
            timings.append(round((perf_counter()-start)*1000, 1))
            if len(timings) == 3:
                break
        assert timings, observed
        nodes = tree["nodes"]
        print("WPF tree", len(nodes), "nodes, IPC ms", timings, "provider ms", tree["elapsed_ms"])
        assert any(node["depth"] > 1 for node in nodes)
        assert any(node["protected"] and not node["name"] for node in nodes)
        lookup = await controller.find_control(window, Selector(automation_id="fixture-editor", ancestor=Selector(role="Window")))
        assert lookup["status"] == "found" and lookup["role"] == "Edit", lookup
        print("WPF standalone lookup ms", lookup["elapsed_ms"])
        assert (await controller.read_tree(window, TreeBudget(max_nodes=2)))["truncated"]
        stale = window.model_copy(update={"stamp": "1"})
        assert (await controller.read_tree(stale))["status"] == "failed"

        actions = [
            Operation(operation="write", selector=Selector(automation_id="fixture-editor"), text="Hello, café — 日本語?"),
            Operation(operation="invoke", selector=Selector(automation_id="fixture-apply"),
                      expected=Selector(name="Applied 1")),
            Operation(operation="select", selector=Selector(automation_id="fixture-options"),
                      option=Selector(role="ListItem", name="Beta")),
            Operation(operation="scroll", selector=Selector(automation_id="fixture-scroll"), direction="down"),
        ]
        for action in actions:
            result = await controller.interact(window, action)
            print(action.operation, result)
            assert result["status"] == "verified", result
            assert not result["fallback"]
        blocked_write = await controller.interact(window, Operation(
            operation="write", selector=actions[0].selector, text="replacement", blank_only=True))
        assert blocked_write["status"] == "failed" and not blocked_write["issued"], blocked_write
        for selector in (Selector(name="Duplicate", role="Button"), Selector(automation_id="fixture-disabled")):
            result = await controller.interact(window, Operation(operation="invoke", selector=selector))
            assert result["status"] == "failed" and not result["issued"], result
        result = await controller.interact(window, actions[1])
        assert result["status"] == "failed" and not result["issued"], result

    asyncio.run(exercise())


@desktop
def test_focus_change_stops_before_enter(uia_fixture, tmp_path):
    async def exercise():
        controller = ComputerController(tmp_path)
        window = controller.identify_window(uia_fixture)
        result = await controller.interact(window, Operation(
            operation="navigate", selector=Selector(automation_id="fixture-focus-editor"),
            text="http://127.0.0.1/fixture",
        ))
        print("Focus safeguard", result)
        assert not result.get("submission_attempted") and not result.get("fallback"), result
        if result["issued"]:
            assert result["status"] == "unverified" and result["message"] == "Target control lost focus.", result
        else:
            assert result["status"] == "failed" and "focus" in result["message"].casefold(), result

    asyncio.run(exercise())


@desktop
def test_notepad_command_through_registry(backend):
    request, _ = backend
    result = request("/commands", {"command": "Open Notepad and write Hello, café — 日本語?"})
    print("Notepad workflow", result)
    assert result["status"] == "completed", result


@pytest.fixture
def search_fixture(monkeypatch, tmp_path):
    searches = []

    class SearchPage(BaseHTTPRequestHandler):
        def handle(self):
            try:
                super().handle()
            except (ConnectionResetError, BrokenPipeError):
                pass

        def do_GET(self):
            query = parse_qs(urlsplit(self.path).query)
            if "q" in query:
                searches.extend(query["q"])
            title = {"blocked fixture": "Access Denied", "offline fixture": "No internet"}.get(
                query.get("q", [""])[0], "Nexus Search Results"
            )
            page = f"<html><title>{title}</title><h1>{title}</h1></html>".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(page)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), SearchPage) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            monkeypatch.setenv("NEXUS_TEST_SEARCH_URL", f"http://127.0.0.1:{server.server_port}/search")
            yield searches
        finally:
            server.shutdown()
            thread.join()
            profile_arg = f"--user-data-dir={tmp_path / 'chrome-workflow-profile'}"
            for process in psutil.process_iter(["name", "cmdline"]):
                try:
                    if (process.info["name"] or "").casefold() == "chrome.exe" and profile_arg in (process.info["cmdline"] or []):
                        process.terminate()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue


@desktop
def test_chrome_command_searches_loopback_fixture(search_fixture, backend):
    request, _ = backend
    result = request("/commands", {"command": "Open Chrome and search for the latest AI news."})
    print("Chrome workflow", result)
    assert result["status"] == "completed", result
    assert search_fixture == ["the latest AI news."]


@desktop
@pytest.mark.parametrize("condition", ["blocked", "offline"])
def test_chrome_classifies_error_pages(condition, search_fixture, backend):
    request, _ = backend
    result = request("/commands", {"command": f"Open Chrome and search for {condition} fixture"})
    assert result["status"] == "failed" and result["data"]["status"] == condition, result
    assert search_fixture == [f"{condition} fixture"]


@desktop
@pytest.mark.skipif(os.getenv("NEXUS_TEST_VOICE") != "1", reason="requires provisioned local voice models")
@pytest.mark.parametrize(("phrase", "tool"), [
    ("Open Notepad and write Hello, how are you?", "notepad_write"),
    ("Open Chrome and search for the latest AI news.", "chrome_search"),
])
def test_spoken_workflow(phrase, tool, search_fixture, backend, tmp_path):
    request, _ = backend
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    speech = tmp_path / "notepad-workflow.wav"
    subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-File",
                    str(Path(__file__).with_name("make_voice_fixture.ps1")), "-Text",
                    phrase, "-OutputPath", str(speech)],
                   check=True, timeout=30)
    result = request("/voice/commands", speech.read_bytes(), content_type="audio/wav")
    print("Spoken workflow", {key: result.get(key) for key in ("status", "tool", "transcript", "message", "voice_ms", "data")})
    assert result["status"] == "completed" and result["tool"] == tool, result["message"]
    if tool == "chrome_search":
        assert len(search_fixture) == 1 and "ai news" in search_fixture[0].casefold()
    else:
        assert "hello" in result["transcript"].casefold()
    assert result["audio"]

