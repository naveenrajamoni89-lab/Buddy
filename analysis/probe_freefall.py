"""Run against the audited Freefall checkout with its src directory on PYTHONPATH."""
import ctypes
from ctypes import wintypes
from time import perf_counter, process_time
import tkinter as tk

import psutil

from freefall.act.events import OSEvent
from freefall.act.windows import WindowsBackend
from freefall.capture.backends import MSSBackend
from freefall.capture.displays_win import list_displays


def main():
    capture_start = perf_counter()
    image = MSSBackend().grab(list_displays()[0], 1000)
    assert image.width > 0 and image.height > 0
    print(f"Upstream live MSS capture {image.width}x{image.height}: {(perf_counter()-capture_start)*1000:.1f} ms")

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.WindowFromPoint.argtypes = (wintypes.POINT,)
    user32.WindowFromPoint.restype = wintypes.HWND
    user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
    user32.GetAncestor.restype = wintypes.HWND
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    cpu_start = process_time()
    root = tk.Tk()
    try:
        root.title("Freefall input validation")
        root.geometry("360x140+100+100")
        root.attributes("-topmost", True)
        editor = tk.Entry(root)
        editor.pack(fill="x", padx=32, pady=48)
        clicked = []
        editor.bind("<ButtonPress-1>", lambda _: clicked.append(True))
        root.update()
        editor.focus_force()
        root.update()
        hwnd = user32.GetAncestor(root.winfo_id(), 2)
        user32.SetForegroundWindow(hwnd)
        root.update()
        x = editor.winfo_rootx() + editor.winfo_width() // 2
        y = editor.winfo_rooty() + editor.winfo_height() // 2
        under_pointer = user32.GetAncestor(user32.WindowFromPoint(wintypes.POINT(x, y)), 2)
        foreground = user32.GetForegroundWindow()
        assert hwnd == under_pointer == foreground, (hwnd, under_pointer, foreground)
        driver = WindowsBackend()
        started = perf_counter()
        driver.post(OSEvent("mouse_down", x, y))
        try:
            root.update()
        finally:
            driver.post(OSEvent("mouse_up", x, y))
        root.update()
        assert clicked and hwnd == user32.GetForegroundWindow()
        driver.post(OSEvent("unicode", text="nexus fixture"))
        root.update()
        assert editor.get() == "nexus fixture"
        print(f"Upstream mouse and keyboard verified: {(perf_counter()-started)*1000:.1f} ms")
        memory = psutil.Process().memory_info()
        print(f"Probe CPU {process_time()-cpu_start:.3f} seconds, peak working set {memory.peak_wset} bytes")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()

