"""Windows worker. One JSON request per process over private pipes."""
import ctypes
from ctypes import wintypes
import json
import sys

import mss
import mss.tools

from dpi import ensure_dpi_aware

user32 = ctypes.WinDLL("user32", use_last_error=True)
ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = (ENUM, wintypes.LPARAM)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))


def list_windows():
    foreground = user32.GetForegroundWindow()
    windows = []

    @ENUM
    def collect(handle, _):
        length = user32.GetWindowTextLengthW(handle)
        if length and user32.IsWindowVisible(handle):
            title = ctypes.create_unicode_buffer(length + 1)
            if user32.GetWindowTextW(handle, title, len(title)):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
                if pid.value:
                    windows.append({"handle": handle, "pid": pid.value, "title": title.value,
                                    "foreground": handle == foreground})
        return True

    if not user32.EnumWindows(collect, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    return windows


def capture():
    # Freefall's MSS backend uses a fresh thread-affine capture object per grab.
    ensure_dpi_aware()
    with mss.MSS() as screen:
        image = screen.grab(screen.monitors[0])
        return mss.tools.to_png(image.rgb, image.size), image.width, image.height


def main():
    request = json.loads(sys.stdin.buffer.readline(1024))
    if request == {"method": "list_windows"}:
        result = list_windows()
        sys.stdout.buffer.write(json.dumps(result).encode("utf-8"))
    elif request == {"method": "capture_screen"}:
        png, width, height = capture()
        sys.stdout.buffer.write(f"{width} {height}\n".encode("ascii"))
        sys.stdout.buffer.write(png)
    else:
        raise ValueError("Unsupported Windows operation")


if __name__ == "__main__":
    main()

