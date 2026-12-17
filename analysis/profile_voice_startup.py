"""Sample cold and warm voice phases with a local WAV fixture."""
import asyncio
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core.orchestrator import Orchestrator
from backend.voice.engine import LocalVoice


def profile(fixture):
    voice = LocalVoice()
    actions = Orchestrator(fixture.parent)
    audio = fixture.read_bytes()
    started = {}
    model_ms = {}

    def observe(frame, event, _):
        if event not in ("call", "return"):
            return
        filename = frame.f_code.co_filename.replace("\\", "/")
        function = frame.f_code.co_name
        if (function == "__init__" and filename.endswith("/faster_whisper/transcribe.py")
                and type(frame.f_locals.get("self")).__name__ == "WhisperModel"):
            stage = "whisper_load_ms"
        elif function == "load" and filename.endswith("/piper/voice.py"):
            stage = "piper_load_ms"
        else:
            return
        if event == "call":
            started[stage] = perf_counter()
        elif stage in started:
            model_ms[stage] = (perf_counter() - started.pop(stage)) * 1000

    for iteration in range(3):
        model_ms.clear()
        sys.setprofile(observe)
        try:
            start = perf_counter()
            transcript = voice.transcribe(audio, "audio/wav")
            transcribed = perf_counter()
            result = asyncio.run(actions.execute(transcript))
            executed = perf_counter()
            wav = voice.synthesize(result["message"])
            finished = perf_counter()
        finally:
            sys.setprofile(None)
        assert result["status"] == "completed" and len(wav) > 44
        decode_recognize = (transcribed - start) * 1000 - model_ms.get("whisper_load_ms", 0)
        synthesis = (finished - executed) * 1000 - model_ms.get("piper_load_ms", 0)
        print(json.dumps({"iteration": iteration + 1, **{key: round(value, 1) for key, value in model_ms.items()},
                          "decode_and_transcribe_ms": round(decode_recognize, 1),
                          "command_ms": round((executed - transcribed) * 1000, 1),
                          "synthesis_ms": round(synthesis, 1)}), flush=True)


if __name__ == "__main__":
    profile(Path(sys.argv[1]))

