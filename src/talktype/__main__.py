"""Entry point: single-instance guard, logging, Qt app."""

import ctypes
import logging
import os
import sys

log = logging.getLogger(__name__)

ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "TalkType-SingleInstance"


def acquire_single_instance() -> bool:
    """Create a named mutex; return False if another instance holds it."""
    ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX_NAME)
    return ctypes.windll.kernel32.GetLastError() != ERROR_ALREADY_EXISTS


def main() -> int:
    # In a windowed app (pythonw / PyInstaller console=False) stdout/stderr are None.
    # Libraries like tqdm/huggingface_hub write progress bars to them and crash.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

    from talktype.logging_setup import setup_logging

    setup_logging()

    if sys.platform == "win32" and not acquire_single_instance():
        log.info("TalkType is already running; exiting.")
        return 0

    from talktype.app import run_app

    return run_app()


if __name__ == "__main__":
    sys.exit(main())
