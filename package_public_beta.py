"""Assemble only an offline-tested, source-matching beta; never launch the UI."""
import hashlib
import json
import shutil
import zipfile
from pathlib import Path
from dotenv import dotenv_values
from beta_release_check import check


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    root = Path(__file__).resolve().parent
    app = root / 'dist_beta/ShwetaBeta'
    exe_hash = digest(app / 'ShwetaBeta.exe')
    smoke = json.loads((root/'logs/beta-packaged-final-self-test.json').read_text(encoding='utf-8-sig'))
    archive = json.loads((root/'logs/beta-final-archive-check.json').read_text())
    regression = json.loads((root/'logs/beta-final-regressions.json').read_text())
    setup = json.loads((root/'logs/beta-setup-lifecycle-result.json').read_text())
    if not all(setup.get(key) for key in ('accepted', 'encrypted_settings_saved',
                                        'saved_connection_reused', 'application_survives_setup')):
        raise SystemExit('Headless first-run connection test must pass before packaging.')
    if not regression.get('successful') or regression.get('tests_run', 0) < 40:
        raise SystemExit('Offline regression suite must pass before packaging.')
    for name, expected in regression['test_files_sha256'].items():
        if digest(root/(name+'.py')) != expected:
            raise SystemExit('Regression tests changed since the passing run.')
    if smoke.get('errors') or not smoke.get('frozen') or smoke.get('exe_sha256') != exe_hash:
        raise SystemExit('Current EXE must pass offline self-test before packaging.')
    if archive.get('stale_modules') or archive.get('embedded_credential_findings') or archive.get('exe_sha256') != exe_hash:
        raise SystemExit('Current EXE must pass source/embedded-credential checks.')
    destination = root / 'release_beta' / ('Shweta-Friends-Beta-' + exe_hash[:12])
    if destination.exists():
        raise SystemExit('Release folder already exists; do not overwrite distributed installers.')
    secrets = [value.encode() for name, value in dotenv_values(root/'.env').items()
               if value and len(value) >= 12 and any(word in name for word in ('KEY','TOKEN','SECRET','PASSWORD'))]
    shutil.copytree(root/'beta_package', destination)
    shutil.copytree(app, destination/'app')
    shutil.copyfile(root/'PUBLIC_BETA_PRIVACY.md', destination/'PRIVACY.md')
    files = sorted(path for path in (destination/'app').rglob('*') if path.is_file())
    manifest = [{'path': path.relative_to(destination/'app').as_posix(), 'sha256': digest(path)} for path in files]
    (destination/'checksums.json').write_text(json.dumps(manifest, indent=2))
    results = {'packaged_offline_self_test': smoke, 'archive_check': archive,
               'regressions': regression, 'first_run_setup': setup}
    for name in ('public-beta-command-benchmark', 'public-beta-registry-check', 'beta-vision-gateway-result', 'beta-local-backend-result'):
        path = root/'logs'/(name+'.json')
        if path.exists():
            results[name] = json.loads(path.read_text(encoding='utf-8-sig'))
    results['scope'] = 'No normal assistant launch. No fresh physical-PC, real microphone or overnight soak test.'
    from verify_installer_payload import verify
    results['real_payload_installer'] = verify(destination)
    (destination/'TEST_RESULTS.json').write_text(json.dumps(results, indent=2))
    scan = check(destination, secrets)
    (root/'logs/beta-final-package-scan.json').write_text(json.dumps(scan, indent=2))
    if scan['findings']:
        raise SystemExit('Package privacy scan failed; no ZIP created.')
    zip_path = destination.with_suffix('.zip')
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as output:
        for path in sorted(destination.rglob('*')):
            if path.is_file():
                output.write(path, path.relative_to(destination.parent).as_posix())
    with zipfile.ZipFile(zip_path) as archive_file:
        bad = archive_file.testzip()
        if bad:
            raise SystemExit('ZIP verification failed: ' + bad)
    checksum = digest(zip_path)
    zip_path.with_suffix('.zip.sha256').write_text(checksum+'  '+zip_path.name+'\n')
    artifact = {'package': str(zip_path), 'bytes': zip_path.stat().st_size,
                'sha256': checksum, 'app_files': len(files), 'privacy_findings': scan['findings']}
    (root/'logs/beta-release-artifact.json').write_text(json.dumps(artifact, indent=2))
    print(json.dumps(artifact, indent=2))


if __name__ == '__main__':
    main()
