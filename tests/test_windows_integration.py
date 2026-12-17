"""Real Windows tests. Enable the interactive desktop checks with NEXUS_TEST_DESKTOP=1."""
import asyncio
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave

import psutil
import pytest

from backend.windows.controller import ComputerController, process_info
from backend.voice.engine import wake_command


@pytest.fixture
def backend(tmp_path):
    token = secrets.token_hex(32)
    offline = os.getenv("NEXUS_TEST_VOICE") == "1" or os.getenv("NEXUS_TEST_KNOWLEDGE_OFFLINE") == "1"
    launcher = [str(Path(__file__).with_name("offline_backend.py"))] if offline else ["-m", "backend.api.main"]
    with subprocess.Popen(
        [sys.executable, *launcher], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        text=True, env={**os.environ, "NEXUS_DATA_DIR": str(tmp_path), "HF_HUB_OFFLINE": "1"},
    ) as child:
        child.stdin.write(token + "\n")
        child.stdin.close()
        try:
            port = json.loads(child.stdout.readline())["port"]

            def request(route, payload=None, authorized=True, content_type="application/json", headers=None):
                headers = {"Content-Type": content_type, **(headers or {})}
                if authorized:
                    headers["Authorization"] = f"Bearer {token}"
                body = payload if isinstance(payload, bytes) else json.dumps(payload).encode() if payload is not None else None
                with urlopen(Request(f"http://127.0.0.1:{port}{route}", body, headers), timeout=90) as response:
                    return json.load(response)

            yield request, psutil.Process(child.pid)
        finally:
            child.terminate()
            child.wait(timeout=5)


def test_backend_communication(backend):
    request, process = backend
    assert request("/health") == {"status": "ready"}
    with pytest.raises(HTTPError, match="401"):
        request("/health", authorized=False)
    with pytest.raises(HTTPError, match="401"):
        request("/models", authorized=False)
    with pytest.raises(HTTPError, match="422"):
        request("/commands", {"command": "ram", "tool": "shell"})
    with pytest.raises(HTTPError, match="413"):
        request("/commands", {"command": "x" * 2500})
    result = request("/commands", {"command": "Report available RAM"})
    assert result["status"] == "completed"
    assert result["data"]["available_bytes"] > 0
    assert request("/commands", {"command": "Open PowerShell"})["status"] == "rejected"
    print("Backend measurement", result["duration_ms"], "ms,", process.memory_info().peak_wset, "peak working set bytes")


def test_knowledge_commands(backend):
    request, _ = backend

    def command(text):
        return request("/commands", {"command": text})

    def index(authorized=True):
        return request("/knowledge/documents", b"The observatory code is Marigold.",
                       authorized=authorized, content_type="application/octet-stream",
                       headers={"X-Nexus-Document": "field%20notes.txt"})

    assert command("Remember test note")["data"]["note_id"] == 1
    assert command("Update note 1 to revised note")["status"] == "completed"
    assert command("Show notes")["data"]["notes"] == [{"id": 1, "text": "revised note"}]
    assert command("Forget note 1")["status"] == "completed"
    assert command("Show notes")["data"]["notes"] == []
    with pytest.raises(HTTPError, match="401"):
        index(authorized=False)
    item = index()["data"]
    assert item["name"] == "field notes.txt"
    assert index()["data"]["existing"] is True
    if os.getenv("NEXUS_TEST_KNOWLEDGE_MODEL") == "1":
        assert item["semantic"] is True
    assert command("List documents")["data"]["documents"][0]["id"] == item["id"]
    sources = command('Find documents near("Marigold")')["data"]["sources"]
    assert sources[0]["document_id"] == item["id"]
    answer = command("Ask documents what is the observatory code?")
    assert "Marigold" in answer["data"]["sources"][0]["excerpt"]
    if os.getenv("NEXUS_TEST_KNOWLEDGE_MODEL") == "1":
        assert "Marigold" in answer["message"] and "[S1]" in answer["message"]
    assert command(f"Remove document {item['id']}")["status"] == "completed"
    assert command("Find documents Marigold")["data"]["sources"] == []


desktop = pytest.mark.skipif(os.getenv("NEXUS_TEST_DESKTOP") != "1", reason="requires an interactive desktop")


@desktop
def test_live_observation(backend, tmp_path):
    request, process = backend
    for command in ("Take a screenshot", "List running applications", "System status"):
        started = perf_counter()
        result = request("/commands", {"command": command})
        assert result["status"] == "completed", result
        assert result["data"]
        print(command, round((perf_counter() - started) * 1000, 1), "ms",
              process.memory_info().rss, "RSS bytes", process.cpu_times())
        if command == "Take a screenshot":
            screenshot = Path(result["data"]["path"])
            assert screenshot.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
            assert result["data"]["width"] > 0
            screenshot.unlink()

    async def inspect():
        controller = ComputerController(tmp_path)
        windows = await controller.list_windows()
        assert windows
        foreground = await controller.get_active_window()
        target = foreground or windows[0]
        assert process_info(target["pid"]) is not None
        started = perf_counter()
        info = await controller.inspect_window(target["handle"])
        assert info["pid"] == target["pid"]
        assert info["control_type"].startswith("ControlType.")
        print("Win32 and UIA verified", round((perf_counter() - started) * 1000, 1), "ms")

    asyncio.run(inspect())


@desktop
@pytest.mark.parametrize("name", ["Notepad", "Calculator", "Chrome", "VS Code"])
def test_live_launch(backend, name):
    request, _ = backend
    response = request("/commands", {"command": f"Open {name}"})
    print(name, response["status"], response.get("duration_ms"), "ms", response.get("message"))
    assert response["status"] == "completed", response
    assert process_info(response["data"]["pid"]) is not None


@pytest.mark.skipif(os.getenv("NEXUS_TEST_VOICE") != "1", reason="requires local voice models")
def test_offline_wake_detection(backend, tmp_path):
    request, _ = backend
    fixture = Path(__file__).with_name("make_voice_fixture.ps1")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"

    def recording(text, name):
        speech = tmp_path / name
        subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-File", str(fixture),
                        "-Text", text, "-OutputPath", str(speech)], check=True, timeout=30)
        return speech.read_bytes()

    clip = recording("Hey Nexus, how much RAM is available?", "wake.wav")
    ordinary = recording("How much RAM is available?", "ordinary.wav")
    for payload, expected in ((clip, True), (ordinary, False)):
        result = request("/voice/wake", payload, content_type="audio/wav")
        assert result["detected"] is expected and result["has_command"] is expected, result
    rejected = request("/voice/wake-command", ordinary, content_type="audio/wav")
    assert rejected["status"] == "rejected" and "audio" not in rejected
    result = request("/voice/wake-command", clip, content_type="audio/wav")
    assert result["tool"] == "ram" and result["status"] == "completed" and result["audio"]


@pytest.mark.parametrize(("phrase", "expected"), [
    ("Hey, Nexus!", ""), ("Hey Nexus, report available RAM.", "report available RAM."),
    ("I said hey Nexus", None), ("Hey Nexuses", None), ("Report available RAM", None),
])
def test_wake_phrase_boundaries(phrase, expected):
    assert wake_command(phrase) == expected


@pytest.mark.skipif(os.getenv("NEXUS_TEST_VOICE") != "1", reason="requires local voice models")
def test_offline_voice_commands(backend, tmp_path):
    request, _ = backend
    assert request("/voice/status") == {"available": True, "message": None}
    with pytest.raises(HTTPError, match="415"):
        request("/voice/commands", b"invalid")
    with pytest.raises(HTTPError, match="422"):
        request("/voice/commands", b"invalid", content_type="audio/wav")

    fixture = Path(__file__).with_name("make_voice_fixture.ps1")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    examples = [
        ("How much RAM is available?", "ram"),
        ("Which applications are running?", "applications"),
        ("Take a screenshot.", "screenshot"),
        ("Open Notepad.", "launch"),
        ("Open Google Chrome.", "launch"),
    ]
    for index, (text, expected) in enumerate(examples):
        speech = tmp_path / f"sample-{index}.wav"
        subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-File", str(fixture),
                        "-Text", text, "-OutputPath", str(speech)], check=True, timeout=30)
        result = request("/voice/commands", speech.read_bytes(), content_type="audio/wav")
        print({key: result.get(key) for key in ("transcript", "tool", "status", "stt_ms", "tts_ms", "voice_ms")})
        assert result["status"] == "completed", result.get("message")
        assert result["tool"] == expected
        if expected == "screenshot":
            Path(result["data"]["path"]).unlink()
        with wave.open(BytesIO(base64.b64decode(result["audio"])), "rb") as audio:
            assert audio.getnframes() > 0
            assert audio.getframerate() == 22050

    silence = BytesIO()
    with wave.open(silence, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(32000))
    quiet = request("/voice/commands", silence.getvalue(), content_type="audio/wav")
    assert quiet["status"] == "rejected"
    assert quiet["transcript"] == ""

