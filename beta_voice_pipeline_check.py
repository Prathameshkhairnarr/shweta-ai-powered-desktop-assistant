"""Synthetic WAV -> real transcription gateway -> local routing; no actions run."""
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from dotenv import dotenv_values
from fastapi.testclient import TestClient
from beta_backend.app import create_app
from assistant.agent_system import MultiAgentBrain


def main():
    key = dotenv_values('.env').get('GROQ_API_KEY')
    if not key:
        raise SystemExit('Owner test provider is not configured')
    os.environ['GROQ_API_KEY'] = key
    expected = ['open_youtube', 'open_calculator', 'open_notepad', 'open_google',
                'open_app', 'volume_up', 'volume_down', 'minimize_all', 'get_time', 'set_timer']
    access = 'synthetic-voice-test-access-token-32'
    brain = MultiAgentBrain.__new__(MultiAgentBrain)
    results = []
    with tempfile.TemporaryDirectory() as folder:
        app = create_app(database=Path(folder)/'quota.db',
            token_hashes={'voice-test': hashlib.sha256(access.encode()).hexdigest()})
        with TestClient(app) as client:
            for index, action in enumerate(expected):
                started = time.perf_counter()
                response = client.post('/v1/transcribe', headers={'Authorization': 'Bearer ' + access},
                    content=Path(f'logs/beta-voice-fixtures/command-{index}.wav').read_bytes())
                transcript = response.json().get('text', '')
                route = brain._fast_path(transcript, 'system') if transcript else None
                actual = route.get('action') if route else None
                result = {'case': index, 'http_status': response.status_code, 'transcript': transcript,
                    'expected': action, 'actual': actual, 'passed': actual == action,
                    'elapsed_seconds': round(time.perf_counter() - started, 3)}
                results.append(result)
                print(json.dumps(result, ensure_ascii=True), flush=True)
    Path('logs/beta-voice-pipeline-results.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    raise SystemExit(int(any(not result['passed'] for result in results)))


if __name__ == '__main__':
    main()
