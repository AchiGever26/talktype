"""Small Win32 helpers: foreground app name, autostart registry toggle."""

import ctypes
import logging
import sys
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE = "TalkType"


def foreground_window_title() -> str:
    """Title of the focused window — in browsers it reflects the active tab."""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        log.exception("Could not read foreground window title")
        return ""


def foreground_app_name() -> str:
    """Executable name of the currently-focused window, e.g. 'notepad.exe'."""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(size.value)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return buf.value.rsplit("\\", 1)[-1]
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        log.exception("Could not resolve foreground app")
    return ""


class _POWER_THROTTLING_STATE(ctypes.Structure):
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("ControlMask", wintypes.ULONG),
        ("StateMask", wintypes.ULONG),
    ]


_PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
_PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
_ProcessPowerThrottling = 4  # PROCESS_INFORMATION_CLASS


def set_eco_mode(enabled: bool) -> None:
    """Windows EcoQoS: let the OS run us efficiently while idle (Task Manager
    shows a green leaf). Cleared again before transcription work."""
    try:
        state = _POWER_THROTTLING_STATE(
            _PROCESS_POWER_THROTTLING_CURRENT_VERSION,
            _PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
            _PROCESS_POWER_THROTTLING_EXECUTION_SPEED if enabled else 0,
        )
        kernel32.SetProcessInformation(
            kernel32.GetCurrentProcess(),
            _ProcessPowerThrottling,
            ctypes.byref(state),
            ctypes.sizeof(state),
        )
    except Exception:
        log.debug("EcoQoS not available", exc_info=True)


def default_input_device_name() -> str:
    """Name of the input device recordings will use right now."""
    try:
        import sounddevice as sd

        idx = sd.default.device[0]
        if idx is None or idx < 0:
            return ""
        return sd.query_devices(idx)["name"]
    except Exception:
        return ""


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    return f'"{sys.executable}" -m talktype'


def set_launch_at_startup(enabled: bool) -> None:
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_VALUE, 0, winreg.REG_SZ, _startup_command())
        else:
            try:
                winreg.DeleteValue(key, APP_VALUE)
            except FileNotFoundError:
                pass
