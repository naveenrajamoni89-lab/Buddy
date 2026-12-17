"""Explicitly download and verify the two voice models. Runtime never calls this."""
from hashlib import file_digest
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

MODELS = Path(__file__).resolve().parent
WHISPER = "https://huggingface.co/Systran/faster-whisper-tiny.en/resolve/0d3d19a32d3338f10357c0889762bd8d64bbdeba"
PIPER = ("https://huggingface.co/rhasspy/piper-voices/resolve/"
         "58a8b9408e89ae616f72cdef2df05ebce43aa58d/en/en_US/lessac/medium")
ASSETS = {
    "whisper-base.en": ("https://huggingface.co/Systran/faster-whisper-base.en/resolve/3d3d5dee26484f91867d81cb899cfcf72b96be6c", {
        "model.bin": "2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef",
        "config.json": "f3bc3821e9fc76a27bae538e11ae5b677dcdd352b4600429ce7951d398569aeb",
        "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
        "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
    }),
    "whisper-tiny.en": (WHISPER, {
        "model.bin": "1a5afae06a4db91c975c9a9d78be5cc110ee4ea022ad57d55492e4550e936b2a",
        "config.json": "14b1b421a90349bc551b881461426b561a874049cb9e4c4864f2ca384f6a7cc5",
        "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
        "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
        "README.md": "1b7816626bf0548e4b71a467f4112b4592924bc818e3117f19aefcc50ce4b6aa",
    }),
    "piper-lessac": (PIPER, {
        "en_US-lessac-medium.onnx": "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f",
        "en_US-lessac-medium.onnx.json": "efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0",
        "MODEL_CARD": "ce49eb457742208166d399a40cdec2c7fa9db77960930031564ab56f12882645",
    }),
}


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def provision():
    for directory, (url, files) in ASSETS.items():
        destination = MODELS / directory
        destination.mkdir(exist_ok=True)
        for name, expected in files.items():
            path = destination / name
            if path.is_file() and digest(path) == expected:
                print(f"Verified {directory}/{name}", flush=True)
                continue
            temporary = None
            try:
                with NamedTemporaryFile(dir=destination, delete=False) as output:
                    temporary = Path(output.name)
                    with urlopen(f"{url}/{name}", timeout=60) as response:
                        shutil.copyfileobj(response, output)
                if digest(temporary) != expected:
                    raise RuntimeError(f"SHA-256 mismatch for {directory}/{name}")
                temporary.replace(path)
                print(f"Provisioned {directory}/{name}", flush=True)
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    provision()

