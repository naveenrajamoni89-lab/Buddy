"""Run with the audited Open.Jarvis checkout on PYTHONPATH."""
import logging
import os
from pathlib import Path
from time import perf_counter, process_time, sleep

import psutil
from open_jarvis.commands.domains.runtime_actions import launch_app
from open_jarvis.runtime.process_runner import run_command
from open_jarvis.ui.ui_smoke import run_ui_smoke


def main():
    cpu = process_time()
    started = perf_counter()
    assert run_ui_smoke()["status"] == "ok"
    print(f"Open.Jarvis GUI startup: {(perf_counter()-started)*1000:.1f} ms")
    started = perf_counter()
    assert launch_app("notepad", speak=print, logger=logging.getLogger("probe"))
    deadline = started + 8
    while perf_counter() < deadline:
        if any((p.info["name"] or "").lower() == "notepad.exe" for p in psutil.process_iter(["name"])):
            break
        sleep(0.15)
    else:
        raise RuntimeError("No Notepad process found")
    print(f"Open.Jarvis launch and Notepad process observation: {(perf_counter()-started)*1000:.1f} ms")
    started = perf_counter()
    tasklist = Path(os.environ["SystemRoot"]) / "System32" / "tasklist.exe"
    result = run_command([str(tasklist), "/FI", "IMAGENAME eq notepad.exe"])
    assert result.returncode == 0
    print(f"Open.Jarvis guarded tasklist: {(perf_counter()-started)*1000:.1f} ms")
    memory = psutil.Process().memory_info()
    print(f"Probe CPU {process_time()-cpu:.3f} seconds, peak working set {memory.peak_wset} bytes")


if __name__ == "__main__":
    main()

