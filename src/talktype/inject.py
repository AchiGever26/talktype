"""Insert text at the cursor of the focused app.

Default method: save clipboard -> set text -> synthesize Ctrl+V -> restore clipboard.
Reliable across native, Electron, browser, and terminal apps, RTL-safe, instant for
long text. Before pasting we release any physically-held modifiers (the user is
often still holding the hotkey's Ctrl when injection starts).

Fallback method: per-character typing via SendInput KEYEVENTF_UNICODE (handles
surrogate pairs), for apps that block paste.
"""

import ctypes
import logging
import threading
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# 64-bit safety: handles/pointers must not be truncated to 32-bit ints.
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_MENU = 0x12  # Alt
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_V = 0x56
VK_RETURN = 0x0D

MODIFIER_VKS = [VK_CONTROL, VK_SHIFT, VK_MENU, VK_LWIN, VK_RWIN]


ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    # Required even though we never send mouse events: SendInput validates
    # cbSize against the FULL union, and MOUSEINPUT is its largest member.
    # Without it sizeof(INPUT) is wrong and SendInput rejects every event.
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUT_UNION)]


def _send_inputs(events: list[tuple[int, int, int]]) -> None:
    """events: list of (wVk, wScan, dwFlags)."""
    if not events:
        return
    array = (INPUT * len(events))()
    for i, (vk, scan, flags) in enumerate(events):
        array[i].type = INPUT_KEYBOARD
        array[i].union.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    sent = user32.SendInput(len(events), array, ctypes.sizeof(INPUT))
    if sent != len(events):
        log.warning("SendInput sent %d/%d events", sent, len(events))


def release_held_modifiers() -> None:
    """Send key-up for any physically-down modifier so paste isn't corrupted."""
    events = []
    for vk in MODIFIER_VKS:
        if user32.GetAsyncKeyState(vk) & 0x8000:
            events.append((vk, 0, KEYEVENTF_KEYUP))
    _send_inputs(events)
    if events:
        time.sleep(0.02)


# --- Clipboard helpers (ctypes; pywin32-free so tests can import this module) ---

kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
user32.EnumClipboardFormats.restype = wintypes.UINT
user32.EnumClipboardFormats.argtypes = [wintypes.UINT]
user32.RegisterClipboardFormatW.restype = wintypes.UINT

# Handle-based (non-HGLOBAL) formats we can't snapshot byte-wise. Images also
# publish CF_DIB (HGLOBAL), so picture clipboards still round-trip through that.
_NON_HGLOBAL_FORMATS = {2, 3, 14, 0x0080, 0x008E}  # BITMAP, METAFILEPICT, ENHMETAFILE, OWNERDISPLAY, DSPENHMETAFILE

_exclusion_format_ids: dict[str, int] | None = None


def _exclusion_formats() -> dict[str, int]:
    """Windows' official opt-outs: these formats on the clipboard tell the OS not
    to record the entry in clipboard history (Win+V) or sync it to the cloud."""
    global _exclusion_format_ids
    if _exclusion_format_ids is None:
        _exclusion_format_ids = {
            name: user32.RegisterClipboardFormatW(name)
            for name in (
                "ExcludeClipboardContentFromMonitorProcessing",
                "CanIncludeInClipboardHistory",
                "CanUploadToCloudClipboard",
            )
        }
    return _exclusion_format_ids


def _put_hglobal(fmt: int, data: bytes) -> bool:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if data:
        ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)
        return False
    return True


def snapshot_clipboard() -> list[tuple[int, bytes]]:
    """Byte-wise copy of every HGLOBAL clipboard format (text, HTML, RTF, DIB
    images, file lists…), so restore preserves whatever the user had copied."""
    if not _open_clipboard():
        return []
    snapshot: list[tuple[int, bytes]] = []
    skip = set(_exclusion_formats().values()) | _NON_HGLOBAL_FORMATS
    try:
        fmt = user32.EnumClipboardFormats(0)
        while fmt:
            if fmt not in skip:
                try:
                    handle = user32.GetClipboardData(fmt)
                    if handle:
                        size = kernel32.GlobalSize(handle)
                        ptr = kernel32.GlobalLock(handle)
                        if ptr and size:
                            snapshot.append((fmt, ctypes.string_at(ptr, size)))
                            kernel32.GlobalUnlock(handle)
                except Exception:
                    log.debug("Skipping clipboard format %d", fmt)
            fmt = user32.EnumClipboardFormats(fmt)
    finally:
        user32.CloseClipboard()
    return snapshot


def restore_clipboard(snapshot: list[tuple[int, bytes]]) -> None:
    """Put the snapshot back; an empty snapshot clears the clipboard so our
    dictation text never lingers as 'what the user last copied'."""
    if not _open_clipboard():
        return
    try:
        user32.EmptyClipboard()
        for fmt, data in snapshot:
            _put_hglobal(fmt, data)
        # The restored entry is a duplicate of one already in Win+V history.
        _put_hglobal(_exclusion_formats()["CanIncludeInClipboardHistory"], b"\x00\x00\x00\x00")
    finally:
        user32.CloseClipboard()


def _open_clipboard(retries: int = 10) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def get_clipboard_text() -> str:
    if not _open_clipboard():
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def set_clipboard_text(text: str, transient: bool = False) -> bool:
    """Put text on the clipboard. With transient=True the entry is flagged so
    Windows keeps it OUT of clipboard history (Win+V) and cloud sync — used for
    our own paste staging so dictations don't pollute the user's history."""
    if not _open_clipboard():
        return False
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"
        if not _put_hglobal(CF_UNICODETEXT, data):
            return False
        if transient:
            zero = b"\x00\x00\x00\x00"
            for fmt in _exclusion_formats().values():
                _put_hglobal(fmt, zero)
        return True
    finally:
        user32.CloseClipboard()


def _paste_keystroke() -> None:
    _send_inputs(
        [
            (VK_CONTROL, 0, 0),
            (VK_V, 0, 0),
            (VK_V, 0, KEYEVENTF_KEYUP),
            (VK_CONTROL, 0, KEYEVENTF_KEYUP),
        ]
    )


_restore_timer: threading.Timer | None = None


def inject_via_clipboard(text: str, paste_delay_ms: int = 150) -> bool:
    global _restore_timer
    if _restore_timer is not None:
        # A new injection supersedes the pending restore of the previous one.
        _restore_timer.cancel()
        _restore_timer = None
    saved = snapshot_clipboard()
    if not set_clipboard_text(text, transient=True):
        log.error("Could not write to clipboard")
        return False
    release_held_modifiers()
    _paste_keystroke()
    time.sleep(max(paste_delay_ms, 50) / 1000)
    # Restore on a timer, not inline: slow apps (Word, remote desktops) read the
    # clipboard well after Ctrl+V, and restoring too early makes them paste the
    # OLD clipboard content. An empty snapshot restores to an empty clipboard.
    delay = max(paste_delay_ms * 4, 1000) / 1000
    _restore_timer = threading.Timer(delay, restore_clipboard, args=(saved,))
    _restore_timer.daemon = True
    _restore_timer.start()
    return True


def inject_via_typing(text: str, interkey_delay_ms: int = 2) -> bool:
    release_held_modifiers()
    for char in text:
        if char in ("\n", "\r"):
            _send_inputs([(VK_RETURN, 0, 0), (VK_RETURN, 0, KEYEVENTF_KEYUP)])
        else:
            units = char.encode("utf-16-le")
            for i in range(0, len(units), 2):
                scan = int.from_bytes(units[i : i + 2], "little")
                _send_inputs(
                    [(0, scan, KEYEVENTF_UNICODE), (0, scan, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
                )
        if interkey_delay_ms:
            time.sleep(interkey_delay_ms / 1000)
    return True


def inject_via_uia(text: str) -> bool:
    """Direct insertion through UI Automation — the clipboard is never touched.
    Returns False when the focused field doesn't support it."""
    from . import uia

    return uia.insert_text_at_caret(text)


def inject(text: str, method: str = "clipboard", paste_delay_ms: int = 150) -> bool:
    """Insert text at the focused cursor. Returns False if nothing could be injected
    (callers should then leave the text on the clipboard and notify the user)."""
    if not text:
        return True
    try:
        if method == "typing":
            return inject_via_typing(text)
        if method == "uia":
            try:
                if inject_via_uia(text):
                    return True
            except Exception:
                log.debug("UIA injection errored; pasting instead", exc_info=True)
            log.info("Direct insertion unavailable in this field - pasting instead")
        return inject_via_clipboard(text, paste_delay_ms)
    except Exception:
        log.exception("Text injection failed")
        try:
            set_clipboard_text(text)
        except Exception:
            pass
        return False
