"""Authenticated loopback API. A launcher supplies the token over stdin."""
import asyncio
import base64
from contextlib import asynccontextmanager
import hmac
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import socket
import sys
from time import perf_counter
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
import uvicorn

from backend.core.orchestrator import Orchestrator
from backend.knowledge.extract import MAX_FILE
from backend.voice.engine import InvalidAudio, LocalVoice, MAX_AUDIO_BYTES, spoken_result, wake_command


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid")
    command: str = Field(min_length=1, max_length=256)


async def read_body(request, limit):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, f"Request payload exceeds {limit} bytes.")
        body.extend(chunk)
    return body


async def until_disconnect(request, operation):
    disconnected = asyncio.Event()

    async def watch():
        while not disconnected.is_set():
            if (await request.receive())["type"] == "http.disconnect":
                disconnected.set()
                task.cancel()

    task = asyncio.create_task(operation)
    watcher = asyncio.create_task(watch())
    try:
        return await task
    except asyncio.CancelledError:
        if disconnected.is_set():
            return {"status": "cancelled", "message": "Connection closed."}
        raise
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


async def voice_worker(function, *args):
    # Leave the voice slot occupied until an already-running native call unwinds.
    task = asyncio.create_task(asyncio.to_thread(function, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise


def create_app(token, data_dir):
    orchestrator = Orchestrator(data_dir)
    voice = LocalVoice()
    voice_slot = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(_):
        data_dir.mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger("nexus.activity")
        handler = RotatingFileHandler(data_dir / "activity.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        try:
            yield
        finally:
            if hasattr(app.state, "monitor"):
                app.state.monitor.cancel()
                await asyncio.gather(app.state.monitor, return_exceptions=True)
            try:
                async with asyncio.timeout(5):
                    await orchestrator.browser.close()
            except Exception:
                logger.warning("browser_shutdown_failed")
            finally:
                logger.removeHandler(handler)
                handler.close()

    def authenticate(authorization: str = Header(default="")):
        if not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "Authentication required.")

    app = FastAPI(lifespan=lifespan, dependencies=[Depends(authenticate)],
                  docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/health")
    async def health():
        return {"status": "ready"}

    @app.post("/desktop/start")
    async def start_desktop():
        if not hasattr(app.state, "monitor"):
            app.state.monitor = asyncio.create_task(orchestrator.desktop.monitor())
        return {"ready": True}

    @app.get("/models")
    async def models():
        return await orchestrator.local_model.status()

    @app.post("/commands")
    async def execute(request: Request):
        try:
            command = Command.model_validate_json(await read_body(request, 2048))
        except ValueError:
            raise HTTPException(422, "Expected a JSON object containing a command.") from None
        return await until_disconnect(request, orchestrator.execute(command.command))

    @app.post("/knowledge/documents")
    async def index_document(request: Request, x_nexus_document: str = Header(default="")):
        if request.headers.get("content-type", "").split(";", 1)[0].lower() != "application/octet-stream":
            raise HTTPException(415, "Upload one document as application/octet-stream.")
        try:
            name = unquote(x_nexus_document, errors="strict")
        except UnicodeError as exc:
            raise HTTPException(422, "Expected a UTF-8 document filename.") from exc
        payload = bytes(await read_body(request, MAX_FILE))
        return await until_disconnect(request, orchestrator.run_knowledge("index", orchestrator.knowledge.add(name, payload)))

    @app.get("/voice/status")
    async def voice_status():
        reason = voice.status()
        return {"available": reason is None, "message": reason}

    @app.post("/voice/commands")
    @app.post("/voice/wake")
    @app.post("/voice/wake-command")
    async def voice_command(request: Request):
        probe = request.url.path == "/voice/wake"
        gated = request.url.path == "/voice/wake-command"
        content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
        if content_type not in ("audio/webm", "audio/wav"):
            raise HTTPException(415, "Expected WebM/Opus or WAV audio.")
        if reason := voice.status():
            raise HTTPException(503, reason)
        payload = await read_body(request, MAX_AUDIO_BYTES)

        async def run():
            if voice_slot.locked():
                raise HTTPException(409, "A voice command is already processing.")
            async with voice_slot:
                started = perf_counter()
                try:
                    transcript = await voice_worker(voice.transcribe, payload, content_type)
                except InvalidAudio as exc:
                    raise HTTPException(422, str(exc)) from exc
                except Exception as exc:
                    logging.getLogger("nexus.activity").exception("voice_transcription_failed")
                    raise HTTPException(503, "Local transcription failed. Check the model setup.") from exc
                recognized = perf_counter()
                if probe or gated:
                    command = wake_command(transcript)
                    if probe:
                        return {"status": "completed", "detected": command is not None,
                                "has_command": bool(command), "stt_ms": round((recognized - started) * 1000, 1)}
                    if not command:
                        return {"status": "rejected", "message": "No command followed the wake phrase."}
                    transcript = command
                if not transcript:
                    return {"status": "rejected", "message": "No speech detected.", "transcript": "",
                            "stt_ms": round((recognized - started) * 1000, 1)}
                if len(transcript) > 256:
                    result = {"status": "rejected", "message": "The spoken command was too long."}
                else:
                    result = await orchestrator.execute(transcript)
                speaking = perf_counter()
                try:
                    wav = await voice_worker(voice.synthesize, spoken_result(result))
                    result["audio"] = base64.b64encode(wav).decode("ascii")
                except Exception:
                    logging.getLogger("nexus.activity").exception("voice_synthesis_failed")
                    result["audio_error"] = "Local speech synthesis failed. The command result is shown below."
                ended = perf_counter()
                result.update(transcript=transcript, stt_ms=round((recognized - started) * 1000, 1),
                              tts_ms=round((ended - speaking) * 1000, 1),
                              voice_ms=round((ended - started) * 1000, 1))
                logging.getLogger("nexus.activity").info(
                    "voice status=%s stt_ms=%.1f tts_ms=%.1f total_ms=%.1f",
                    result["status"], result["stt_ms"], result["tts_ms"], result["voice_ms"],
                )
                return result

        return await until_disconnect(request, run())

    return app


async def serve(token, data_dir):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        server = uvicorn.Server(uvicorn.Config(create_app(token, data_dir), access_log=False,
                                               proxy_headers=False, limit_concurrency=20, timeout_graceful_shutdown=3))
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started and not serving.done():
            await asyncio.sleep(0.02)
        if server.started:
            print(json.dumps({"port": listener.getsockname()[1]}), flush=True)
        await serving


if __name__ == "__main__":
    token = sys.stdin.readline(256).strip()
    if len(token) < 32 or not token.isascii():
        sys.exit("A launcher must supply an ASCII session token of at least 32 characters.")
    default = Path(os.environ["LOCALAPPDATA"]) / "Nexus AI"
    asyncio.run(serve(token, Path(os.getenv("NEXUS_DATA_DIR", default)).resolve()))

