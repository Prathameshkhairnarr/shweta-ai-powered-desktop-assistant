"""
Read the live Windows media session (SMTC) — what Spotify / any media app is
actually playing: title, artist, playback position and play/pause state.

This needs NO Spotify API or Premium: Windows exposes it at the OS level for any
app that reports media (the same data behind the volume-overlay media widget).
Used to sync the dock's karaoke lyrics to the real song position and to stop
them when the song is paused.

Requires `winsdk` (pip install winsdk). Degrades to None if not installed.
"""

import asyncio
import logging

logger = logging.getLogger(__name__)

try:
    from winsdk.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as _MediaManager,
    )
    from winsdk.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as _Status,
    )
    _AVAILABLE = True
except Exception:  # pragma: no cover - platform/dep dependent
    _AVAILABLE = False


def available() -> bool:
    return _AVAILABLE


async def _read(prefer: str = "spotify"):
    mgr = await _MediaManager.request_async()
    sessions = list(mgr.get_sessions())
    target = None
    for s in sessions:
        try:
            if prefer in (s.source_app_user_model_id or "").lower():
                target = s
                break
        except Exception:
            continue
    if target is None:
        # When a specific app was requested (e.g. "spotify") but it has no media
        # session, DON'T fall back to whatever is current — that grabs an unrelated
        # browser tab (e.g. a Google Drive video) and syncs lyrics to the wrong
        # thing. Only use the current session for a generic request.
        if prefer and prefer.lower() not in ("", "any", "current"):
            return None
        target = mgr.get_current_session()
    if target is None:
        return None

    info = await target.try_get_media_properties_async()
    tl = target.get_timeline_properties()
    pb = target.get_playback_info()

    try:
        pos = tl.position.total_seconds()
    except Exception:
        pos = 0.0
    try:
        dur = tl.end_time.total_seconds()
    except Exception:
        dur = 0.0
    try:
        playing = pb.playback_status == _Status.PLAYING
    except Exception:
        playing = True

    try:
        src = (target.source_app_user_model_id or "").strip()
    except Exception:
        src = ""

    return {
        "title": (info.title or "").strip(),
        "artist": (info.artist or "").strip(),
        "position": float(pos),
        "duration": float(dur),
        "playing": bool(playing),
        "source": src,
    }


def get_now_playing(prefer: str = "spotify"):
    """Return {title, artist, position, duration, playing} or None.

    `position` is the live playback position in seconds — the key to real sync.
    """
    if not _AVAILABLE:
        return None
    try:
        return asyncio.run(_read(prefer))
    except Exception as exc:
        logger.debug("[MediaSession] read failed: %s", exc)
        return None
