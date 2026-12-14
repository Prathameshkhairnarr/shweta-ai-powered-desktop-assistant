"""Local owner backend launcher. Credentials come only from .env.backend."""
import json
import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / '.beta-tools'))
from dotenv import load_dotenv
load_dotenv(root / '.env.backend')

if __name__ == '__main__':
    hashes = json.loads(os.getenv('SHWETA_BETA_TOKEN_HASHES', '{}'))
    if not hashes or not os.getenv('GROQ_API_KEY'):
        raise SystemExit('Configure .env.backend with provider keys and per-user token hashes first. See beta_backend/README.md.')
    import uvicorn
    from beta_backend.app import create_app
    uvicorn.run(create_app(), host='127.0.0.1', port=int(os.getenv('SHWETA_BETA_PORT', '8787')), workers=1,
                access_log=False, log_level='warning')
