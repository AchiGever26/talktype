"""Pause playing music/video while dictating, resume afterward.

Uses the Windows media-session API (the same one the keyboard media keys and
the volume flyout use), so only sessions that were actually PLAYING get paused,
and only those get resumed. Everything is fail-soft: with no WinRT bindings or
no media sessions, dictation just proceeds without touching playback.
"""

import asyncio
import logging
import threading

log = logging.getLogger(__name__)

try:  # modular pywinrt packages
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as _Manager,
    )
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as _Status,
    )
except ImportError:  # pragma: no cover - fallback for the monolithic package
    try:
        from winsdk.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as _Manager,
        )
        from winsdk.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionPlaybackStatus as _Status,
        )
    except ImportError:
        _Manager = None
        _Status = None


class MediaPauser:
    """pause() on recording start, resume() when the dictation lands."""

    def __init__(self):
        self._paused_apps: list[str] = []
        self._lock = threading.Lock()

    @property
    def available(self) -> bool:
        return _Manager is not None

    # Both entry points run on a throwaway thread: WinRT asyncio calls must not
    # block the Qt main thread, and dictation never waits on them.

    def pause(self) -> None:
        if not self.available:
            return
        threading.Thread(target=self._run, args=(self._pause,), daemon=True).start()

    def resume(self) -> None:
        if not self.available:
            return
        threading.Thread(target=self._run, args=(self._resume,), daemon=True).start()

    def _run(self, coro_fn) -> None:
        try:
            asyncio.run(coro_fn())
        except Exception:
            log.debug("Media control failed", exc_info=True)

    async def _pause(self) -> None:
        manager = await _Manager.request_async()
        paused = []
        for session in manager.get_sessions():
            try:
                info = session.get_playback_info()
                if info and info.playback_status == _Status.PLAYING:
                    if await session.try_pause_async():
                        paused.append(session.source_app_user_model_id)
            except Exception:
                log.debug("Could not pause one media session", exc_info=True)
        with self._lock:
            self._paused_apps = paused
        if paused:
            log.info("Paused media: %s", ", ".join(paused))

    async def _resume(self) -> None:
        with self._lock:
            apps, self._paused_apps = self._paused_apps, []
        if not apps:
            return
        manager = await _Manager.request_async()
        for session in manager.get_sessions():
            try:
                if session.source_app_user_model_id in apps:
                    await session.try_play_async()
            except Exception:
                log.debug("Could not resume one media session", exc_info=True)
