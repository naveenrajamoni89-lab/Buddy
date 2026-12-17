"""Private Windows IPC and application-specific launch verification."""
import asyncio
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import uuid
import winreg

import psutil
from backend.windows.uia import Operation, Selector, TreeBudget, WindowIdentity

NATIVE = Path(__file__).resolve().parents[2] / "windows-native" / "Nexus.Windows"
APPS = {
    "chrome": ("Chrome", "chrome.exe", {"chrome.exe"}, "Google/Chrome/Application"),
    "notepad": ("Notepad", "notepad.exe", {"notepad.exe"}, None),
    "calculator": ("Calculator", "calc.exe", {"calculatorapp.exe", "calculator.exe", "calc.exe"}, None),
    "vscode": ("VS Code", "Code.exe", {"code.exe"}, "Microsoft VS Code"),
    "paint": ("Paint", "mspaint.exe", {"mspaint.exe"}, None),
    "edge": ("Microsoft Edge", "msedge.exe", {"msedge.exe"}, "Microsoft/Edge/Application"),
    "firefox": ("Firefox", "firefox.exe", {"firefox.exe"}, "Mozilla Firefox"),
    "word": ("Word", "WINWORD.EXE", {"winword.exe"}, "Microsoft Office/root/Office16"),
    "excel": ("Excel", "EXCEL.EXE", {"excel.exe"}, "Microsoft Office/root/Office16"),
    "powerpoint": ("PowerPoint", "POWERPNT.EXE", {"powerpnt.exe"}, "Microsoft Office/root/Office16"),
}
FILETIME_EPOCH_TICKS = 504911232000000000


class ToolError(Exception):
    pass


def resolve_app(app):
    name, executable, _, subdirectory = APPS[app]
    if subdirectory is None:
        candidates = [Path(os.environ["SystemRoot"]) / "System32" / executable]
    else:
        candidates = []
        key_path = rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{executable}"
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                try:
                    with winreg.OpenKey(root, key_path, 0, winreg.KEY_READ | view) as key:
                        candidates.append(Path(os.path.expandvars(winreg.QueryValue(key, None).strip('"'))))
                except OSError:
                    continue
        for variable in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            base = os.getenv(variable)
            if base:
                for folder in (Path(base), Path(base) / "Programs"):
                    candidates.append(folder / subdirectory / executable)
    for candidate in candidates:
        if candidate.is_absolute() and candidate.name.casefold() == executable.casefold() and candidate.is_file():
            return candidate
    raise ToolError(f"{name} executable was not found.")


def process_info(pid):
    try:
        process = psutil.Process(pid)
        with process.oneshot():
            return {"exe": process.name(), "ram_bytes": process.memory_info().rss,
                    "cpu_seconds": round(sum(process.cpu_times()[:2]), 3)}
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def verify_launch(windows, previous, executables, lookup=process_info):
    for window in windows:
        process = lookup(window["pid"])
        if process and process["exe"].casefold() in executables:
            if window["handle"] not in previous or window["foreground"]:
                return {**window, **process}
    return None


class ComputerController:
    def __init__(self, data_dir):
        self.screenshots = data_dir / "screenshots"
        self.chrome_profile = (data_dir / "chrome-workflow-profile").resolve()
        self.launch_lock = asyncio.Lock()

    async def _invoke(self, command, payload=b"", timeout=8):
        child = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            output, error = await asyncio.wait_for(child.communicate(payload), timeout)
        except (TimeoutError, asyncio.CancelledError):
            if child.returncode is None:
                try:
                    child.kill()
                except ProcessLookupError:
                    pass
            await child.wait()
            raise
        if child.returncode != 0:
            raise ToolError(error.decode("utf-8", errors="replace").strip().splitlines()[-1]
                            if error.strip() else "Windows worker failed.")
        return output

    async def _worker(self, method):
        return await self._invoke(
            [sys.executable, str(NATIVE / "worker.py")],
            (json.dumps({"method": method}) + "\n").encode("ascii"),
        )

    async def list_windows(self):
        return json.loads(await self._worker("list_windows"))

    async def get_active_window(self):
        return next((window for window in await self.list_windows() if window["foreground"]), None)

    async def inspect_window(self, handle):
        return await self._uia(handle, {"operation": "inspect"})

    async def _uia(self, handle, request, timeout=8):
        if type(handle) is not int or handle <= 0:
            raise ValueError("Expected a positive window handle")
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        output = await self._invoke([str(powershell), "-NoProfile", "-NonInteractive", "-MTA", "-File",
                                     str(NATIVE / "uia.ps1"), "-Handle", str(handle)],
                                    (json.dumps(request) + "\n").encode("ascii"), timeout)
        try:
            return json.loads(output)
        except ValueError as exc:
            raise ToolError("Windows UI Automation returned an invalid response.") from exc

    def identify_window(self, observed):
        """Get the same process start stamp the native worker checks on first use."""
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetProcessTimes.argtypes = (wintypes.HANDLE, *(ctypes.POINTER(wintypes.FILETIME),) * 4)
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel.OpenProcess(0x1000, False, observed["pid"])
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            if not kernel.GetProcessTimes(handle, *(ctypes.byref(value) for value in times)):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel.CloseHandle(handle)
        created = times[0]
        ticks = (created.dwHighDateTime << 32) | created.dwLowDateTime
        return WindowIdentity(window=observed["handle"], pid=observed["pid"], stamp=str(ticks + FILETIME_EPOCH_TICKS))

    async def read_tree(self, window: WindowIdentity, budget: TreeBudget = TreeBudget()):
        try:
            return await self._uia(window.window, {"operation": "tree", **window.model_dump(), **budget.model_dump()},
                                   timeout=7 + budget.budget_ms / 1000)
        except TimeoutError:
            return {"nodes": [], "truncated": True, "status": "timeout"}

    async def find_control(self, window: WindowIdentity, selector: Selector):
        return await self._uia(window.window, {"operation": "find", "selector": selector.model_dump(),
                                              **window.model_dump(), **TreeBudget().model_dump()})

    async def interact(self, window: WindowIdentity, action: Operation, budget: TreeBudget = TreeBudget()):
        request = {**window.model_dump(), **budget.model_dump(), **action.model_dump()}
        try:
            result = await self._uia(window.window, request, timeout=24 if action.operation == "navigate" else 14)
            if (result.get("stage") == "lookup" and result.get("issued") is False and
                    ("Unrecognized error." in result.get("message", "") or
                     result.get("message") == "Control was not found.")):
                # The native bridge confirms the first request stopped before mutation.
                result = await self._uia(window.window, request, timeout=10)
                result["retry"] = "refreshed_unissued_lookup"
            return result
        except (TimeoutError, ToolError, OSError):
            # The action may already have reached the application. Observe and never replay it blindly.
            try:
                observed = await self._uia(window.window, {"operation": "inspect"}, timeout=4)
                present = observed.get("pid") == window.pid and observed.get("stamp") == window.stamp
            except (TimeoutError, ToolError, OSError):
                present = False
            return {"status": "unverified", "message": "The UI action acknowledgement was lost.",
                    "target_observed": present, "retry": "suppressed"}

    async def capture_screen(self):
        header, _, png = (await self._worker("capture_screen")).partition(b"\n")
        width, height = map(int, header.split())
        if (len(png) < 33 or png[:8] != b"\x89PNG\r\n\x1a\n"
                or struct.unpack(">II", png[16:24]) != (width, height)
                or width < 1 or height < 1):
            raise ToolError("The captured image failed PNG verification.")
        self.screenshots.mkdir(parents=True, exist_ok=True)
        path = self.screenshots / f"{uuid.uuid4().hex}.png"
        temporary = path.with_suffix(".tmp")
        try:
            temporary.write_bytes(png)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        return {"path": str(path), "width": width, "height": height, "bytes": len(png)}

    async def launch(self, app, *, new_window=False):
        name, _, executables, _ = APPS[app]
        async with self.launch_lock:
            executable = resolve_app(app)
            previous = {window["handle"] for window in await self.list_windows()}
            arguments = {"chrome": ["--new-window", "about:blank"], "vscode": ["--new-window"]}.get(app, [])
            if app == "chrome" and new_window:
                self.chrome_profile.mkdir(parents=True, exist_ok=True)
                arguments = [f"--user-data-dir={self.chrome_profile}", "--no-first-run",
                             "--no-default-browser-check", "--disable-background-networking", *arguments]
            # An Electron editor can export Node mode and VS Code IPC settings.
            environment = {key: value for key, value in os.environ.items()
                           if key != "ELECTRON_RUN_AS_NODE" and not key.startswith("VSCODE_")}
            subprocess.Popen([str(executable), *arguments], env=environment, shell=False, cwd=executable.parent,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                windows = await self.list_windows()
                if new_window:
                    windows = [window for window in windows if window["handle"] not in previous
                               and (app != "chrome" or window["title"].endswith(" - Google Chrome"))]
                observed = verify_launch(windows, previous, executables, process_info)
                if observed:
                    return name, observed
                await asyncio.sleep(0.2)
            raise ToolError(f"{name} was launched, but Windows did not expose a verified application window.")

    async def applications(self):
        applications = {}
        for window in await self.list_windows():
            pid = window["pid"]
            if pid not in applications:
                process = process_info(pid)
                if process:
                    applications[pid] = {"pid": pid, **process, "windows": []}
            if pid in applications:
                applications[pid]["windows"].append(window["title"])
        return sorted(applications.values(), key=lambda process: process["exe"].casefold())

