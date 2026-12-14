"""Create private local backend settings without printing or shipping credentials."""
import hashlib
import json
import secrets
from pathlib import Path
from dotenv import dotenv_values


def main():
    root = Path(__file__).resolve().parent
    destination = root / '.env.backend'
    if destination.exists():
        raise SystemExit('Existing .env.backend preserved; edit it deliberately to change invitations.')
    original = dotenv_values(root/'.env')
    if not original.get('GROQ_API_KEY') or not original.get('MURF_API_KEY'):
        raise SystemExit('Owner Groq and Murf keys must be configured first; no settings were written.')
    token = secrets.token_urlsafe(32)
    values = {name: original.get(name, '') for name in ('GROQ_API_KEY', 'MURF_API_KEY', 'GEMINI_API_KEY')}
    values.update(SHWETA_CHAT_MODEL='qwen/qwen3.8-27b', SHWETA_VISION_MODEL='gemini-flash-lite-latest',
        SHWETA_BETA_TOKEN_HASHES=json.dumps({'owner-local': hashlib.sha256(token.encode()).hexdigest()}),
        SHWETA_BETA_DAILY_LIMIT='200', SHWETA_BETA_DATABASE='beta-data/quota.sqlite3')
    private = root/'beta-data/invites'; private.mkdir(parents=True, exist_ok=True)
    invitation = private/'owner-local.json'
    with invitation.open('x', encoding='utf-8') as stream:
        json.dump({'url': 'http://127.0.0.1:8787', 'token': token,
                   'scope': 'Owner PC only. Create a distinct token per friend after deploying HTTPS.'}, stream, indent=2)
    with destination.open('x', encoding='utf-8') as stream:
        for name, value in values.items():
            if '\n' in str(value) or '\r' in str(value):
                raise ValueError('Backend settings must be single-line values')
            # Unquoted values also work with Docker --env-file, which does not
            # interpret dotenv quote syntax. Generated values contain no comments.
            stream.write(name + '=' + str(value) + '\n')
    print('Private local backend configured. No provider credentials or tokens were printed.')
    print('Local invitation: beta-data/invites/owner-local.json (do not include in friends package).')


if __name__ == '__main__':
    main()
