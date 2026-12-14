"""Desktop access to the owner-hosted gateway; no provider keys required."""
import os
from urllib.parse import urlsplit


def credentials():
    url = os.getenv("SHWETA_BETA_URL", "").strip().rstrip("/")
    token = os.getenv("SHWETA_BETA_TOKEN", "").strip()
    if not url or not token:
        return None
    parsed = urlsplit(url)
    local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if (parsed.scheme != "https" and not (local and parsed.scheme == "http")) or \
            parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Beta server must use HTTPS (HTTP allowed only on localhost)")
    if not parsed.hostname or len(token) < 24 or any(c.isspace() for c in token):
        raise ValueError("Invalid beta access settings")
    return url, token


def post(path, *, data=None, json=None, timeout=12):
    import requests
    settings = credentials()
    if settings is None:
        raise RuntimeError("Beta access is not configured")
    url, token = settings
    response = requests.post(url + path, headers={"Authorization": "Bearer " + token},
        data=data, json=json, timeout=timeout, allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError(f"Beta service unavailable ({response.status_code})")
    return response


def complete(prompt, system=None):
    messages = ([{"role": "system", "content": system}] if system else [])
    messages.append({"role": "user", "content": prompt})
    response = post('/v1/chat/completions', json={"messages": messages})
    return response.json()['choices'][0]['message']['content'].strip()
