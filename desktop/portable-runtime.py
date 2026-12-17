"""Copy a pinned Windows Python installation and dependencies into the release."""
import json
from importlib import metadata
from pathlib import Path
import shutil
import sys
import sysconfig

if sys.version_info[:2] != (3, 13) or sysconfig.get_platform() != "win-amd64":
    raise SystemExit("The portable release requires Python 3.13 on Windows x64.")

resources = Path(sys.argv[1])
project = Path(__file__).resolve().parents[1]
runtime = resources / "python"
runtime.mkdir()
base = Path(sys.base_prefix)
for source in [base / "python.exe", base / "LICENSE.txt", *base.glob("*.dll")]:
    shutil.copy2(source, runtime)
for directory in ("DLLs", "Lib"):
    shutil.copytree(base / directory, runtime / directory,
                    ignore=shutil.ignore_patterns("__pycache__", "site-packages", "test", "idlelib", "ensurepip"))

packages = runtime / "Lib/site-packages"
for requirements in ("requirements.txt", "requirements-knowledge.txt", "requirements-voice.txt", "requirements-browser.txt"):
    for line in (project / requirements).read_text().splitlines():
        if "==" not in line:
            continue
        name, version = line.split("==")
        dist = metadata.distribution(name)
        if dist.version != version:
            raise ValueError(f"Expected {name} {version}, found {dist.version}")
        for entry in dist.files or ():
            if ".." in entry.parts or entry.suffix == ".pyc":
                continue
            target = packages / entry
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dist.locate_file(entry), target)

(runtime / "python313._pth").write_text(
    ".\nLib\nDLLs\nLib/site-packages\n..\n../windows-native/Nexus.Windows\nimport site\n")
for name in ("whisper-base.en", "whisper-tiny.en", "piper-lessac"):
    if name == "whisper-base.en" and not (project / "models" / name).exists():
        continue
    shutil.copytree(project / "models" / name, resources / "models" / name)
(resources / "nexus-runtime.json").write_text(json.dumps({"python": "python/python.exe"}))
