"""
Premium unlock system for Shweta — gates the 3D roaming desktop companion.

Design (fully offline, forgery-proof):
  * Each premium key is an Ed25519-signed token. The PRIVATE signing key lives
    only on the developer's machine (license_private.key / env, never shipped).
  * The app embeds ONLY the PUBLIC key, so it can VERIFY a key but can never
    MINT one. A pirate cannot forge a working key without the private key.
  * On unlock we bind the key to this machine (machine fingerprint) and cache
    it in %APPDATA%/Shweta/premium.json so the user enters it only once.

Key format:  SHW-<base64url(payload[10] + signature[64])>
  payload = b"SW" | ver(1) | plan(1) | issued_days(2) | expiry_days(2) | id(2)
  (days are counted from 2020-01-01; expiry_days == 0 means lifetime.)
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import struct
from datetime import date
from pathlib import Path
from typing import Optional, Tuple, Dict

logger = logging.getLogger(__name__)

# ── Embedded PUBLIC verification key (safe to ship; cannot sign) ──
_PUBLIC_KEY_B64 = "FF77ZP/9Hcv+cXzxZIQm3BQjyeIDblctdcjdQZeF7hE="

_MAGIC = b"SW"
_VER = 2
_EPOCH = date(2020, 1, 1)

PLAN_NAMES = {1: "Premium (Lifetime)", 2: "Premium"}

# ── Local unlock state ──
APPDATA = Path(os.environ.get("APPDATA", str(Path.home())))
STATE_DIR = APPDATA / "Shweta"
try:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass
PREMIUM_STATE = STATE_DIR / "premium.json"


def _days_to(d: date) -> int:
    return (d - _EPOCH).days


def machine_id() -> str:
    """A stable-but-anonymous fingerprint for this machine (no PII leaves it)."""
    parts = []
    # Windows MachineGuid — survives hostname changes, unique per install.
    try:
        import winreg  # type: ignore
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                           r"SOFTWARE\Microsoft\Cryptography")
        guid, _ = winreg.QueryValueEx(k, "MachineGuid")
        winreg.CloseKey(k)
        parts.append(str(guid))
    except Exception:
        pass
    try:
        import uuid
        parts.append(str(uuid.getnode()))  # MAC-derived node id
    except Exception:
        pass
    raw = "|".join(parts) or "unknown-machine"
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _verify_signature(payload: bytes, sig: bytes) -> bool:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PublicKey,
        )
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(_PUBLIC_KEY_B64))
        pub.verify(sig, payload)  # raises on bad signature
        return True
    except Exception:
        return False


def verify_code(code: str) -> Tuple[bool, Dict]:
    """Validate a premium key's signature and expiry.

    Returns (ok, info). info has plan/plan_name/expiry (and 'error' when not ok).
    """
    if not code:
        return False, {"error": "empty"}
    # Strip a leading "SHW-" prefix (case-insensitive) and any whitespace. The
    # remaining token is base64url and CASE-SENSITIVE, so never upper/lower it.
    body = code.strip().replace(" ", "").replace("\n", "")
    if body[:4].upper() == "SHW-":
        body = body[4:]
    body += "=" * (-len(body) % 4)  # restore padding
    try:
        token = base64.urlsafe_b64decode(body)
    except Exception:
        return False, {"error": "bad format"}
    if len(token) != 10 + 64:
        return False, {"error": "bad length"}
    payload, sig = token[:10], token[10:]
    if payload[:2] != _MAGIC:
        return False, {"error": "not a Shweta key"}
    ver = payload[2]
    if ver != _VER:
        return False, {"error": "unsupported version"}
    if not _verify_signature(payload, sig):
        return False, {"error": "invalid key"}
    plan = payload[3]
    issued_days, expiry_days, kid = struct.unpack(">HHH", payload[4:10])
    info = {
        "plan": plan,
        "plan_name": PLAN_NAMES.get(plan, "Premium"),
        "id": kid,
        "issued": str(_EPOCH.fromordinal(_EPOCH.toordinal() + issued_days)),
        "expiry": None,
    }
    if expiry_days:
        exp = date.fromordinal(_EPOCH.toordinal() + expiry_days)
        info["expiry"] = str(exp)
        if _days_to(date.today()) > expiry_days:
            return False, {"error": "expired", "expiry": str(exp)}
    return True, info


def is_premium() -> bool:
    """True only if a valid, machine-bound premium key is cached locally."""
    try:
        if not PREMIUM_STATE.exists():
            return False
        st = json.loads(PREMIUM_STATE.read_text())
        if st.get("machine_id") != machine_id():
            return False  # license json copied to another machine → blocked
        ok, _ = verify_code(st.get("code", ""))
        return ok
    except Exception:
        return False


def activate_premium(code: str) -> Tuple[bool, str]:
    """Verify a key and, if valid, bind + cache it to this machine."""
    ok, info = verify_code(code)
    if not ok:
        reason = info.get("error", "invalid")
        if reason == "expired":
            return False, f"Ye key expire ho chuki hai (valid tak: {info.get('expiry')})."
        return False, "Galat key. Jis se khareeda uske paas se sahi key lein."
    st = {
        "code": code.strip(),
        "machine_id": machine_id(),
        "plan": info["plan"],
        "plan_name": info["plan_name"],
        "activated_at": str(date.today()),
        "expiry": info.get("expiry"),
    }
    try:
        PREMIUM_STATE.write_text(json.dumps(st, indent=2))
    except Exception as exc:
        return False, f"Save nahi hua: {exc}"
    logger.info("[Premium] Unlocked (%s) on this machine.", info["plan_name"])
    return True, f"Premium unlock ho gaya — {info['plan_name']}! 3D roaming avatar ab aapka hai."


def deactivate_premium() -> None:
    try:
        if PREMIUM_STATE.exists():
            PREMIUM_STATE.unlink()
    except Exception:
        pass
