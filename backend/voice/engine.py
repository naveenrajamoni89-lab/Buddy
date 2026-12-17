"""Bounded local ASR and synthesis. Model files are provisioned separately."""
from importlib.util import find_spec
from io import BytesIO
import os
from pathlib import Path
import re
import wave

MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_AUDIO_SECONDS = 15
RATE = 16000
MODEL_ROOT = Path(__file__).resolve().parents[2] / "models"
ASR_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")


class InvalidAudio(ValueError):
    pass


def wake_command(transcript):
    match = re.match(r"^\s*hey[\s,]+nexus\b[\s,.!?:;–—-]*", transcript, re.IGNORECASE)
    return transcript[match.end():].strip() if match else None


def spoken_result(result):
    if result.get("tool") == "browser" and (result.get("data") or {}).get("browser_text"):
        excerpt = " ".join(result["data"]["browser_text"].split())
        return excerpt if len(excerpt) <= 300 else f"{excerpt[:300].rsplit(' ', 1)[0]}."
    if result.get("tool") == "applications" and result.get("data"):
        aliases = {"chrome": "Chrome", "code": "Visual Studio Code", "calculatorapp": "Calculator"}
        names = dict.fromkeys(app["exe"].lower().removesuffix(".exe") for app in result["data"])
        summary = ", ".join(aliases.get(name, name) for name in list(names)[:8])
        return f"Running applications include {summary}."
    return result["message"]


def decode_audio(payload, content_type):
    if not payload or len(payload) > MAX_AUDIO_BYTES:
        raise InvalidAudio("Recording is empty or exceeds the audio size limit.")
    import av
    import numpy as np

    format_name = {"audio/webm": "webm", "audio/wav": "wav"}.get(content_type)
    if not format_name:
        raise InvalidAudio("Expected WebM/Opus or WAV audio.")
    limit = RATE * MAX_AUDIO_SECONDS
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE)
    chunks = []
    count = 0

    def append(frames):
        nonlocal count
        for frame in frames:
            count += frame.samples
            if count > limit:
                raise InvalidAudio("Recording exceeds 15 seconds.")
            chunks.append(frame.to_ndarray().reshape(-1))

    try:
        with av.open(BytesIO(payload), format=format_name) as container:
            if not container.streams.audio:
                raise InvalidAudio("The recording contains no audio.")
            for frame in container.decode(audio=0):
                append(resampler.resample(frame))
            append(resampler.resample(None))
    except (av.error.FFmpegError, OverflowError, EOFError) as exc:
        raise InvalidAudio("The recording could not be decoded.") from exc
    if count < RATE // 4:
        raise InvalidAudio("Hold the microphone button while speaking.")
    samples = np.concatenate(chunks)
    if not np.isfinite(samples).all():
        raise InvalidAudio("The recording contains invalid audio samples.")
    return samples


class LocalVoice:
    def __init__(self):
        preferred = MODEL_ROOT / "whisper-base.en"
        if not all((preferred / name).is_file() for name in ASR_FILES):
            preferred = MODEL_ROOT / "whisper-tiny.en"
        self.asr_dir = Path(os.getenv("NEXUS_WHISPER_DIR", preferred)).resolve()
        self.voice_path = Path(os.getenv(
            "NEXUS_PIPER_MODEL", MODEL_ROOT / "piper-lessac/en_US-lessac-medium.onnx"
        )).resolve()
        self.recognizer = None
        self.speaker = None

    def status(self):
        if not all(find_spec(package) for package in ("av", "numpy", "faster_whisper", "piper")):
            return "Install the optional voice dependencies."
        if not all((self.asr_dir / name).is_file() for name in ASR_FILES):
            return "Provision the local Faster-Whisper model."
        if not self.voice_path.is_file() or not self.voice_path.with_suffix(".onnx.json").is_file():
            return "Provision the local Piper voice and its configuration."
        return None

    def transcribe(self, payload, content_type):
        samples = decode_audio(payload, content_type)
        if self.recognizer is None:
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
            from faster_whisper import WhisperModel

            self.recognizer = WhisperModel(str(self.asr_dir), device="cpu", compute_type="int8",
                                           cpu_threads=2, num_workers=1, local_files_only=True)
        segments, _ = self.recognizer.transcribe(
            samples, language="en", beam_size=5, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 450, "speech_pad_ms": 350}, condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()

    def synthesize(self, message):
        if self.speaker is None:
            from piper import PiperVoice

            self.speaker = PiperVoice.load(self.voice_path, use_cuda=False)
        output = BytesIO()
        with wave.open(output, "wb") as audio:
            self.speaker.synthesize_wav(message, audio)
        return output.getvalue()

