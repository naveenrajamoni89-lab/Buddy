"""Unit tests with explicit mocks for launch and process verification."""
import asyncio

import pytest

from backend.commands.router import Action, route_local_intent
from backend.core.orchestrator import Orchestrator
from backend.windows import controller


@pytest.mark.parametrize(("command", "tool", "app"), [
    ("Open Chrome.", "launch", "chrome"), ("Open Notepad", "launch", "notepad"),
    ("Open Calculator", "launch", "calculator"), ("Open VS Code", "launch", "vscode"),
    ("Take a screenshot", "screenshot", None),
    ("List currently running applications", "applications", None),
    ("Report available RAM", "ram", None),
])
def test_router(command, tool, app):
    assert route_local_intent(command) == Action(tool=tool, app=app)


@pytest.mark.parametrize("command", ["open powershell", "open chrome && whoami", "delete my files"])
def test_unsupported_commands(command):
    assert route_local_intent(command) is None


def test_action_verification_requires_matching_process_and_new_or_foreground_window():
    window = {"handle": 1, "pid": 42, "foreground": False}
    identify = lambda _: {"exe": "notepad.exe"}
    assert controller.verify_launch([window], {1}, {"notepad.exe"}, identify) is None
    assert controller.verify_launch([window], set(), {"chrome.exe"}, identify) is None
    assert controller.verify_launch([window], set(), {"notepad.exe"}, identify)["pid"] == 42


def test_launch_uses_fixed_executable_and_waits_for_window(monkeypatch, tmp_path):
    async def run():
        worker = controller.ComputerController(tmp_path)
        windows = iter([[], [{"handle": 5, "pid": 42, "foreground": True}]])
        launches = []

        async def list_windows():
            return next(windows)

        executable = tmp_path / "notepad.exe"
        monkeypatch.setattr(worker, "list_windows", list_windows)
        monkeypatch.setattr(controller, "resolve_app", lambda _: executable)
        monkeypatch.setattr(controller, "process_info", lambda _: {"exe": "notepad.exe"})
        monkeypatch.setattr(controller.subprocess, "Popen", lambda args, **options: launches.append((args, options)))
        name, result = await worker.launch("notepad")
        assert (name, result["pid"]) == ("Notepad", 42)
        assert launches[0][0] == [str(executable)]
        assert launches[0][1]["shell"] is False

    asyncio.run(run())


def test_registry_rejects_unsupported_request(tmp_path):
    reply = asyncio.run(Orchestrator(tmp_path).execute("open cmd"))
    assert reply["status"] == "rejected"

