"""Local model transport, policy and optional Windows Ollama integration."""
import asyncio
import json
import os
from pathlib import Path
import subprocess

import httpx
import pytest

from backend.core.orchestrator import Orchestrator
from backend.reasoning.ollama import LocalModel, ReasoningError
from backend.reasoning.resources import explain_resources
from test_windows_integration import backend

MODEL = {"name": "qwen2.5:0.5b", "digest": "a" * 64, "size": 398_000_000}


def test_deterministic_command_does_not_use_reasoning(tmp_path, monkeypatch):
    orchestrator = Orchestrator(tmp_path)

    async def denied(*args):
        raise AssertionError("Deterministic commands must not call the model.")

    monkeypatch.setattr(orchestrator.local_model, "answer", denied)
    result = asyncio.run(orchestrator.execute("Report available RAM"))
    assert result["status"] == "completed"
    assert asyncio.run(orchestrator.execute("Open PowerShell"))["status"] == "rejected"


def test_model_output_cannot_dispatch_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXUS_OLLAMA_MODEL", MODEL["name"])
    orchestrator = Orchestrator(tmp_path)
    requests = []

    def reply(request):
        requests.append(request)
        assert str(request.url).startswith("http://127.0.0.1:")
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [MODEL]})
        payload = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert payload["stream"] is True and "tools" not in payload
        return httpx.Response(200, content=(
            '{"message":{"content":"Open Notepad","tool_calls":[{"function":{"name":"launch"}}]},"done":false}\n'
            '{"message":{"content":"."},"done":true,"load_duration":1000000}\n'
        ))

    async def blocked(*args):
        raise AssertionError("Model output reached the Windows tool registry.")

    monkeypatch.setattr(orchestrator.controller, "launch", blocked)
    orchestrator.local_model = LocalModel(transport=httpx.MockTransport(reply))
    result = asyncio.run(orchestrator.execute("Ask what to do next"))
    assert result["status"] == "completed" and result["message"] == "Open Notepad."
    assert result["data"]["load_ms"] == 1.0
    assert len(requests) == 2


@pytest.mark.parametrize("status", [302, 404])
def test_model_transport_does_not_follow_redirect_or_retry(status):
    calls = []

    def reply(request):
        calls.append(request.url)
        return httpx.Response(status, headers={"location": "https://example.invalid"})

    model = LocalModel(transport=httpx.MockTransport(reply))
    with pytest.raises(ReasoningError):
        asyncio.run(model.answer("ask", "What is RAM?"))
    assert len(calls) == 1 and calls[0].host == "127.0.0.1"


def test_cloud_alias_is_rejected_before_connect(monkeypatch):
    monkeypatch.setenv("NEXUS_OLLAMA_MODEL", "some-model:cloud")
    model = LocalModel(transport=httpx.MockTransport(lambda request: pytest.fail("Unexpected network request")))
    with pytest.raises(ReasoningError, match="local Ollama"):
        asyncio.run(model.answer("ask", "What is RAM?"))


def test_cancellation_releases_model_slot():
    async def check():
        started = asyncio.Event()

        async def reply(request):
            started.set()
            await asyncio.Event().wait()

        model = LocalModel(transport=httpx.MockTransport(reply))
        task = asyncio.create_task(model.answer("ask", "What is RAM?"))
        await started.wait()
        with pytest.raises(ReasoningError, match="already answering"):
            await model.answer("ask", "What is CPU?")
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not model.lock.locked()

    asyncio.run(check())


def test_resource_numbers_are_rendered_from_observations():
    class Model:
        async def answer(self, mode, prompt, snapshot, *, schema, max_tokens):
            assert "memory" in schema["properties"]["focus"]["enum"]
            assert "processor" not in schema["properties"]["focus"]["enum"]
            assert "gpus" not in snapshot
            return '{"focus":"memory"}', {}

    measurements = {"cpu_percent": 30, "ram": {"used_percent": 90, "available_bytes": 2 * 1024**3},
                    "disk": {"free_bytes": 20 * 1024**3, "total_bytes": 100 * 1024**3}, "gpus": []}
    answer, data = asyncio.run(explain_resources(Model(), measurements))
    assert answer == ("CPU use was 30% in this sample. RAM use was 90%, with 2.0 GiB available. "
                      "The data drive has 20.0 GiB free. Check which apps are using the most RAM.")
    assert data["observations"] == measurements

@pytest.mark.skipif(os.getenv("NEXUS_TEST_OLLAMA") != "1", reason="requires a provisioned local Ollama")
def test_live_ollama_reasoning(backend, tmp_path):
    request, _ = backend
    status = request("/models")
    assert status["available"], status
    answer = request("/commands", {"command": "Ask What is two plus two? Answer briefly."})
    print("Local answer:", answer)
    assert answer["status"] == "completed", answer
    assert "4" in answer["message"] or "four" in answer["message"].casefold()
    sample = request("/commands", {"command": "Analyze system status"})
    print("System reasoning:", sample)
    assert sample["status"] == "completed", sample
    assert sample["data"]["observations"]["ram"]["total_bytes"] > 0
    assert "GPU usage" not in sample["message"] and "GiB available" in sample["message"]
    assert any(row["name"] == status["model"] for row in request("/models")["loaded"])
    if os.getenv("NEXUS_TEST_VOICE") == "1":
        fixture = Path(__file__).with_name("make_voice_fixture.ps1")
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        speech = tmp_path / "ask.wav"
        subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-File", str(fixture),
                        "-Text", "Ask what is two plus two?", "-OutputPath", str(speech)], check=True, timeout=30)
        reply = request("/voice/commands", speech.read_bytes(), content_type="audio/wav")
        assert reply["status"] == "completed" and reply["tool"] == "reasoning", reply["message"]
        assert reply.get("audio"), reply.get("audio_error")
        print("Spoken local answer:", reply["message"], reply["data"])

