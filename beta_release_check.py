"""Fail closed on accidental private account data in a beta release tree."""
import argparse
import json
from pathlib import Path


FORBIDDEN = {'.env', 'activation_bundle.json', 'license_private.key', 'contacts.json',
             '.gmail_token.json', '.spotify_cache', 'user_memory.json', 'notes.json',
             'connection.json', 'install-state.json', 'quota.sqlite3', 'owner-local.json'}


def check(root, secrets=()):
    findings = []
    files = [path for path in root.rglob('*') if path.is_file()]
    for path in files:
        relative = str(path.relative_to(root))
        if (path.name.lower() in FORBIDDEN or path.name.lower().startswith('.env') or
                path.suffix.lower() == '.log' or 'training_samples' in path.parts):
            findings.append({'path': relative, 'reason': 'private runtime file'})
        if secrets:
            # Scan all files, including native binaries, with overlapping chunks.
            overlap = max(map(len, secrets)) - 1
            tail = b''
            with path.open('rb') as stream:
                while chunk := stream.read(1024 * 1024):
                    data = tail + chunk
                    if any(secret in data for secret in secrets):
                        findings.append({'path': relative, 'reason': 'configured credential bytes'})
                        break
                    tail = data[-overlap:] if overlap else b''
    if not files:
        findings.append({'path': '.', 'reason': 'empty release'})
    return {'files_checked': len(files), 'findings': findings}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('release', type=Path)
    parser.add_argument('--check-owner-env', action='store_true')
    args = parser.parse_args()
    secrets = []
    if args.check_owner_env:
        from dotenv import dotenv_values
        for name, value in dotenv_values('.env').items():
            if value and len(value) >= 12 and any(word in name for word in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD')):
                secrets.append(value.encode())
    result = check(args.release.resolve(), secrets)
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result['findings']))


if __name__ == '__main__':
    main()
