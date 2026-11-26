"""
Developer-only tool: mint Shweta premium keys.

The Ed25519 PRIVATE key must be available as either:
  * file  license_private.key  (base64, in project root — gitignored), or
  * env   SHWETA_LICENSE_PRIVKEY  (base64)

NEVER ship or commit the private key. Keys you mint here unlock the premium
3D roaming companion on a customer's machine.

Usage:
  python tools/gen_premium_code.py                 # 1 lifetime key
  python tools/gen_premium_code.py -n 20           # 20 lifetime keys
  python tools/gen_premium_code.py --days 365       # a key valid 365 days
  python tools/gen_premium_code.py --newkeys        # mint a fresh keypair
"""
from __future__ import annotations

import argparse
import base64
import os
import secrets
import struct
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRIV_FILE = ROOT / "license_private.key"
EPOCH = date(2020, 1, 1)
MAGIC = b"SW"
VER = 2


def _load_priv():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    b64 = os.environ.get("SHWETA_LICENSE_PRIVKEY", "").strip()
    if not b64 and PRIV_FILE.exists():
        b64 = PRIV_FILE.read_text().strip()
    if not b64:
        sys.exit("No private key. Set SHWETA_LICENSE_PRIVKEY or create license_private.key")
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(b64))


def _new_keys():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as s
    pk = Ed25519PrivateKey.generate()
    priv = pk.private_bytes(s.Encoding.Raw, s.PrivateFormat.Raw, s.NoEncryption())
    pub = pk.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)
    PRIV_FILE.write_text(base64.b64encode(priv).decode())
    print("Saved private key ->", PRIV_FILE)
    print("Embed this in assistant/premium.py _PUBLIC_KEY_B64:")
    print("  " + base64.b64encode(pub).decode())


def _mint(pk, plan: int, days: int) -> str:
    issued = (date.today() - EPOCH).days
    expiry = issued + days if days > 0 else 0
    kid = secrets.randbelow(65536)
    payload = MAGIC + struct.pack(">BBHHH", VER, plan, issued, expiry, kid)
    sig = pk.sign(payload)
    body = base64.urlsafe_b64encode(payload + sig).decode().rstrip("=")
    return "SHW-" + body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", "--count", type=int, default=1)
    ap.add_argument("--days", type=int, default=0, help="0 = lifetime")
    ap.add_argument("--newkeys", action="store_true")
    args = ap.parse_args()

    if args.newkeys:
        _new_keys()
        return

    pk = _load_priv()
    plan = 1 if args.days == 0 else 2
    for _ in range(args.count):
        print(_mint(pk, plan, args.days))


if __name__ == "__main__":
    main()
