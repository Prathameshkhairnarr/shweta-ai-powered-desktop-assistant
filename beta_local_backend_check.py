"""Start only the loopback backend, verify invitation auth, then stop it."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
import requests


def main():
    root = Path(__file__).resolve().parent
    invitation = json.loads((root/'beta-data/invites/owner-local.json').read_text())
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    env = dict(os.environ, SHWETA_BETA_PORT=str(port))
    endpoint = f'http://127.0.0.1:{port}'
    with (root/'logs/beta-local-backend-process.log').open('w') as output:
        process = subprocess.Popen([sys.executable, str(root/'run_beta_backend.py')], cwd=root,
            env=env, stdout=output, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 20
            while True:
                if process.poll() is not None:
                    raise RuntimeError('Backend exited before health check')
                try:
                    health = requests.get(endpoint+'/health', timeout=1)
                    if health.status_code == 200:
                        break
                except requests.RequestException:
                    pass
                if time.monotonic() > deadline:
                    raise RuntimeError('Backend startup timed out')
                time.sleep(.2)
            unauthorized = requests.get(endpoint+'/v1/session', timeout=3).status_code
            authorized = requests.get(endpoint+'/v1/session', timeout=3,
                headers={'Authorization': 'Bearer '+invitation['token']}).status_code
            assert unauthorized == 401 and authorized == 200
            report = {'health': health.status_code, 'unauthorized': unauthorized,
                      'authorized_local_invitation': authorized, 'assistant_started': False}
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill(); process.wait(timeout=5)
    report['backend_stopped_after_test'] = process.poll() is not None
    (root/'logs/beta-local-backend-result.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report))


if __name__ == '__main__':
    main()
