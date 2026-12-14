"""Export a credential-free server deployment bundle; does not deploy anything."""
import hashlib
import json
import zipfile
from pathlib import Path
from dotenv import dotenv_values


def main():
    root = Path(__file__).resolve().parent
    destination = root/'release_beta/Shweta-Backend-Deploy.zip'
    destination.parent.mkdir(exist_ok=True)
    files = [root/'.dockerignore', root/'run_beta_backend.py']
    files += [root/'beta_backend'/name for name in
              ('__init__.py', 'app.py', 'requirements.txt', 'Dockerfile', '.env.example', 'README.md', 'create_invite.py')]
    secrets = [value.encode() for name, value in dotenv_values(root/'.env').items()
               if value and len(value) >= 12 and any(word in name for word in ('KEY','TOKEN','SECRET','PASSWORD'))]
    manifest = []
    with zipfile.ZipFile(destination, 'x', zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            data = path.read_bytes()
            if any(secret in data for secret in secrets):
                raise SystemExit('Owner credential found; deployment export stopped.')
            relative = path.relative_to(root).as_posix()
            archive.writestr(relative, data)
            manifest.append({'path': relative, 'sha256': hashlib.sha256(data).hexdigest()})
        archive.writestr('checksums.json', json.dumps(manifest, indent=2))
    with zipfile.ZipFile(destination) as archive:
        assert archive.testzip() is None
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    destination.with_suffix('.zip.sha256').write_text(digest+'  '+destination.name+'\n')
    print(json.dumps({'bundle': str(destination), 'files': len(files), 'sha256': digest,
                      'credentials_included': False, 'deployed': False}, indent=2))


if __name__ == '__main__':
    main()
