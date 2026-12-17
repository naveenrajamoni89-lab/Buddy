"""Foreground window identity and explicit context commands."""
import asyncio
import ctypes
from ctypes import wintypes
import json
import os
import re
import psutil

from .controller import ToolError, process_info
from .uia import Operation, Selector, TreeBudget

user = ctypes.WinDLL("user32")
user.GetForegroundWindow.restype = wintypes.HWND
user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]


def foreground():
    handle = user.GetForegroundWindow()
    pid = wintypes.DWORD()
    if handle and user.GetWindowThreadProcessId(handle, ctypes.byref(pid)):
        return handle, pid.value
    return None


def talk_pressed():
    return all(user.GetAsyncKeyState(key) & 0x8000 for key in (0x20, 0x56))


class DesktopContext:
    def __init__(self, controller):
        self.controller = controller
        self.desktop_pid = int(os.environ.get("NEXUS_DESKTOP_PID", os.getppid()))
        self.enabled = "NEXUS_DESKTOP_PID" in os.environ
        self.current = None

    def targets_browser(self, profile):
        if not self.enabled or not self.current:
            return True
        try:
            args = psutil.Process(self.current[1]).cmdline()
            return any(arg.casefold() == f"--user-data-dir={profile}".casefold() for arg in args)
        except psutil.Error:
            return False

    def external_window(self):
        window = foreground()
        if window and window[1] == self.desktop_pid:
            return self.current
        return window

    async def monitor(self):
        held = False
        tick = 0
        while True:
            down = talk_pressed()
            if down != held:
                held = down
                print(json.dumps({"talk": held}), flush=True)
            if self.enabled and tick % 12 == 0:
                self.current = self.external_window()
            tick += 1
            await asyncio.sleep(0.03)

    async def run(self, phrase, intent=None):
        key = phrase.strip().casefold().rstrip(".!?")
        if key in ("enable screen context", "disable screen context"):
            self.enabled = key.startswith("enable")
            self.current = self.external_window() if self.enabled else None
            return ("Screen context is on." if self.enabled else "Screen context is off."), {"context": self.enabled}
        write = re.fullmatch(r"(?:type|write) (.+?) (?:here|in this window)", phrase.strip(), re.I)
        if not intent and key not in ("what is on my screen", "what's on my screen", "read this screen",
                       "list buttons", "do this task", "scroll up", "scroll down") and not write:
            return None
        if not self.enabled:
            raise ToolError("Enable screen context, then use Space + V with the target window active.")
        target = self.current
        if not target or target != self.external_window():
            raise ToolError("The active window changed. Focus the target and try again.")
        handle, pid = target
        app = (process_info(pid) or {}).get("exe", "")
        window = self.controller.identify_window({"handle": handle, "pid": pid})
        if write:
            if app.casefold() != "notepad.exe":
                raise ToolError("Focus a blank Notepad editor to use “type … here”.")
            action = Operation(operation="write", selector=Selector(role="Document", name="Text editor"),
                               text=write[1], blank_only=True, keyboard=True)
        else:
            tree = await self.controller.read_tree(window, TreeBudget(max_nodes=400, budget_ms=2500))
            nodes = [node for node in tree.get("nodes", []) if not node.get("protected")]
            if target != self.external_window() or not self.enabled:
                raise ToolError("The active window changed during inspection.")
            if intent and intent[0] in ("click", "close"):
                label = intent[1]
                ancestor = None
                if intent[0] == "close":
                    tabs = [node for node in nodes if node["role"] == "TabItem" and node.get("selected")]
                    if len(tabs) != 1 or not tabs[0]["name"]:
                        raise ToolError("I couldn't identify one selected tab. Bring it into view and try again.")
                    ancestor = Selector(role="TabItem", name=tabs[0]["name"])
                    matches = [node for node in nodes if node["role"] == "Button" and
                               node["parent"] == tabs[0]["index"] and node["name"].casefold() in ("close", "close tab")]
                else:
                    matches = [node for node in nodes if node["role"] in ("Button", "Hyperlink", "MenuItem")
                               and node["enabled"] and node["name"].casefold() == label]
                if len(matches) != 1 or tree.get("truncated"):
                    raise ToolError("I couldn't identify one matching control. Give its exact visible label.")
                match = matches[0]
                action = Operation(operation="invoke", selector=Selector(role=match["role"], name=match["name"],
                                                                       ancestor=ancestor))
            elif key.startswith("scroll"):
                areas = [node for node in nodes if "Scroll" in node["patterns"] and node["enabled"]]
                if len(areas) != 1 or tree.get("truncated"):
                    raise ToolError("I couldn't identify one scrollable area in this window.")
                area = areas[0]
                action = Operation(operation="scroll", direction=key.split()[1],
                                   selector=Selector(role=area["role"], automation_id=area["automation_id"] or None,
                                                     name=area["name"] or None))
            else:
                buttons = list(dict.fromkeys(node["name"][:60] for node in nodes
                                             if node["role"] == "Button" and node["name"] and node["enabled"]))
                details = " Buttons include " + ", ".join(buttons[:8]) + "." if buttons else ""
                if key == "do this task":
                    return f"You're in {app}. Which task should I perform?{details}", {"_status": "clarification"}
                return f"Active application: {app}.{details}", None
        if self.external_window() != target or not self.enabled:
            raise ToolError("The target is no longer active.")
        result = await self.controller.interact(window, action)
        if result["status"] != "verified":
            return result.get("message") or "I couldn't verify the change.", {"_status": result["status"]}
        return f"Verified the change in {app}.", None
