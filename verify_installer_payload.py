"""Verify the real payload installs/undoes in a workspace fixture without launching it."""
import hashlib
import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path


def verify(package):
    workspace = Path(__file__).resolve().parent
    fixture = (workspace/'logs'/('payload-install-'+uuid.uuid4().hex)).resolve()
    assert fixture.is_relative_to((workspace/'logs').resolve())
    fixture.mkdir(parents=True)
    test_package = fixture/'package'; test_package.mkdir()
    for name in ('Install.ps1', 'UndoInstall.ps1', 'checksums.json'):
        shutil.copyfile(package/name, test_package/name)
    # Hard links save space; the installer only reads this source and copies to target.
    shutil.copytree(package/'app', test_package/'app', copy_function=os.link)
    target = fixture/'Programs/ShwetaBeta'
    assert target.resolve().is_relative_to(fixture)
    command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File']
    result = subprocess.run(command+[str(test_package/'Install.ps1'), '-Destination', str(target), '-NoShortcut'],
        capture_output=True, text=True, timeout=300, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError('Real-payload install failed: '+result.stderr[-1000:])
    manifest = json.loads((package/'checksums.json').read_text())
    for item in manifest:
        path = (target/item['path']).resolve()
        if not path.is_relative_to(target):
            raise RuntimeError('Manifest path escaped installation')
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != item['sha256']:
                raise RuntimeError('Installed file differs: '+item['path'])
    for _ in range(2):
        result = subprocess.run(command+[str(test_package/'UndoInstall.ps1')],
            capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode or target.exists():
            raise RuntimeError('Real-payload undo failed: '+result.stderr[-1000:])
    report = {'installed_files_verified': len(manifest), 'fresh_install': 'passed',
              'undo': 'passed', 'repeated_undo': 'passed', 'assistant_launched': False,
              'desktop_shortcut_created': False}
    (workspace/'logs/beta-real-installer-result.json').write_text(json.dumps(report, indent=2))
    return report
