"""Live gateway check using a generated square; never captures the desktop."""
import base64
import hashlib
import io
import json
import secrets
import tempfile
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi.testclient import TestClient
from PIL import Image
from beta_backend.app import create_app


def main():
    load_dotenv('.env')
    token = secrets.token_urlsafe(32)
    output = io.BytesIO()
    Image.new('RGB', (32, 32), 'black').save(output, format='JPEG')
    with tempfile.TemporaryDirectory() as folder:
        app = create_app(database=Path(folder)/'quota.db',
            token_hashes={'synthetic-check': hashlib.sha256(token.encode()).hexdigest()})
        started = time.monotonic()
        with TestClient(app) as client:
            response = client.post('/v1/vision', headers={'Authorization': 'Bearer ' + token},
                json={'prompt': 'Name the dominant color in one word.',
                      'image_base64': base64.b64encode(output.getvalue()).decode()})
        report = {'status': response.status_code, 'seconds': round(time.monotonic()-started, 3),
                  'synthetic_image_only': True, 'passed': False}
        if response.status_code == 200:
            report['passed'] = 'black' in response.json()['choices'][0]['message']['content'].lower()
        Path('logs/beta-vision-gateway-result.json').write_text(json.dumps(report, indent=2))
        print(json.dumps(report))
        raise SystemExit(not report['passed'])


if __name__ == '__main__':
    main()
