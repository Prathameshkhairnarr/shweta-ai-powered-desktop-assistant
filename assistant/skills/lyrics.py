"""
Lyrics fetcher for Shweta's dock "lyric mode".

Uses lrclib.net — a free, no-key API that returns time-synced (LRC) lyrics for
a huge catalogue. We parse the LRC into (timestamp, line) pairs so the dock can
scroll them karaoke-style as the song plays.
"""

import logging
import re
from typing import List, Optional, Tuple

import requests

logger = logging.getLogger(__name__)

_LRC_LINE = re.compile(r"\[(\d+):(\d+)(?:[.:](\d+))?\](.*)")


def _parse_lrc(lrc: str) -> List[Tuple[float, str]]:
    """Parse LRC text into sorted (seconds, line) pairs, blank lines dropped."""
    out: List[Tuple[float, str]] = []
    for raw in lrc.splitlines():
        m = _LRC_LINE.match(raw.strip())
        if not m:
            continue
        mm, ss, frac, txt = m.groups()
        t = int(mm) * 60 + int(ss)
        if frac:
            t += int(frac) / (100 if len(frac) == 2 else 1000)
        txt = txt.strip()
        if txt:
            out.append((float(t), txt))
    out.sort(key=lambda x: x[0])
    return out


def _clean_query(query: str) -> str:
    """Reduce a messy play-command OR YouTube video title down to just the song.

    Handles junk like "In Dino 4K Music Video - Life In A Metro | Pritam | Soham"
    → "in dino life in a metro" so lrclib can actually match it."""
    q = query
    # drop bracketed junk: (Official Video), [HD], {Lyrical} ...
    q = re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", " ", q)
    # a pipe usually separates the title from a credits list — keep the title side
    q = q.split("|")[0]
    q = q.lower()
    # common video-title / play-command junk words
    junk = ("official", "video", "music", "lyrical", "lyrics", "lyric", "4k", "8k",
            "hd", "hq", "full", "audio", "song", "songs", "mv", "remastered",
            "remaster", "feat", "ft", "remix", "cover", "live", "version",
            "t series", "t-series", "sony", "records", "entertainment", "india",
            "play", "karo", "kar do", "bajao", "baja", "lagao", "laga do",
            "chala do", "chalao", "gana", "gaana", "youtube", "yt", "pe", "par",
            "mera", "koi", "sunao", "suna")
    for w in junk:
        q = re.sub(r"\b" + re.escape(w) + r"\b", " ", q)
    q = re.sub(r"[-–—_]", " ", q)              # dashes/underscores → space
    q = re.sub(r"\s+", " ", q).strip()
    return q or query


def fetch_synced_lyrics(query: str) -> Tuple[Optional[List[Tuple[float, str]]], Optional[str]]:
    """
    Look up a song by free-text query.

    Returns (synced_lines, plain_text):
      - synced_lines: list of (seconds, line) if time-synced lyrics exist, else None
      - plain_text: full plain lyrics if available, else None
    """
    q = _clean_query(query)
    try:
        r = requests.get(
            "https://lrclib.net/api/search",
            params={"q": q},
            timeout=6,
            headers={"User-Agent": "Shweta-Assistant/1.0 (personal use)"},
        )
        if r.status_code != 200:
            logger.info("[Lyrics] search HTTP %s for %r", r.status_code, q)
            return None, None
        data = r.json()
        if not data:
            logger.info("[Lyrics] no results for %r", q)
            return None, None
        best = next((it for it in data if it.get("syncedLyrics")), data[0])
        synced = best.get("syncedLyrics")
        plain = best.get("plainLyrics")
        if synced:
            lines = _parse_lrc(synced)
            logger.info("[Lyrics] synced lyrics found for %r (%d lines)", q, len(lines))
            return (lines or None), plain
        if plain:
            logger.info("[Lyrics] only plain lyrics for %r", q)
            return None, plain
    except Exception as exc:
        logger.warning("[Lyrics] fetch failed: %s", exc)
    return None, None
