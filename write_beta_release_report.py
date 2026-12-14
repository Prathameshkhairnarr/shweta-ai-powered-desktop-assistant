"""Summarize completed release evidence, not intended or pending test outcomes."""
import json
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    def read(name):
        return json.loads((root/'logs'/name).read_text(encoding='utf-8-sig'))
    artifact = read('beta-release-artifact.json')
    smoke = read('beta-packaged-final-self-test.json')
    regressions = read('beta-final-regressions.json')
    benchmark = read('public-beta-command-benchmark.json')
    install = read('beta-real-installer-result.json')
    archive = read('beta-final-archive-check.json')
    scan = read('beta-final-package-scan.json')
    assert not smoke['errors'] and regressions['successful'] and not archive['stale_modules']
    assert not scan['findings'] and not benchmark['failures']
    zip_path = Path(artifact['package'])
    text = f'''# Shweta friends beta release report

The desktop ZIP has passed the checks below. It is an invitation beta installer,
not a publicly deployed service or a guarantee of zero bugs on every PC.

## Deliverables

- Friends setup: `{zip_path.relative_to(root).as_posix()}`
- ZIP SHA-256: `{artifact['sha256']}`
- ZIP size: {artifact['bytes'] / 1024**2:.1f} MiB
- Server deployment bundle: `release_beta/Shweta-Backend-Deploy.zip`
- Installer: extract ZIP, then click `INSTALL_BETA.cmd`; no automatic assistant launch.
- Friend rollback: close app, then click `UNDO_INSTALL.cmd` in the same extracted folder.
- Development rollback: `ROLLBACK_PUBLIC_BETA.cmd`; all 581 original files verified.

## Completed validation

| Check | Result and scope |
|---|---|
| Offline regression suite | {regressions['tests_run']} tests passed, no failures/errors/skips |
| Frozen EXE | Imports, Windows crypto, synthetic audio processing, local VAD and routing passed |
| Avatar assets | Correct packaged serving paths checked; same model binary preserved |
| Source parity | {archive['source_modules_checked']} project modules checked; no stale modules |
| Credential scan | Embedded Python code and {scan['files_checked']} package files checked; no configured-owner credential/private-file findings |
| Real installer payload | {install['installed_files_verified']} installed files hash-verified; fresh install, undo and repeated undo passed |
| Update safety | Inert version fixtures proved update/restore and corrupted-package rejection |
| Command shortcuts | {benchmark['commands']} routing cases passed; median {benchmark['median_ms']} ms, p95 {benchmark['p95_ms']} ms |
| Backend | Real loopback startup, valid-token acceptance and unauthorized rejection passed; test server stopped |
| First-run setup | Headless dialog acceptance, real Windows encryption, saved-token reuse and Qt lifetime passed; server mocked |
| Vision gateway | Real provider answered correctly for a synthetic black image; no desktop capture |
| ZIP | Archive CRC verified; external SHA-256 file produced |

Normal Shweta UI, microphone capture and desktop command execution were not used
for these tests. The packaged self-test ran from a separate working directory with
Python environment overrides cleared and isolated test user data.

Earlier synthetic speech fixtures passed 10/10 after the transcription-hint and
spoken-number timer fixes. These are synthetic recordings, not a noisy-microphone
acceptance test. Routing milliseconds do not include transcription, network or TTS.
The command inventory is 136 desktop handlers / 133 metadata actions; the 78-case
benchmark is not an end-to-end test of every registered action.

## Fixes carried into this package

- Python 3.12.13 packaging runtime; existing working Python environment preserved.
- Torch native dependency loaded before Qt; corrected frozen avatar import/assets.
- Digital silence bypasses spectral gating; invalid denoiser output falls back safely.
- Provider credentials stay on the backend; personal tokens use Windows protection.
- Corrected the DPAPI encryption return value and kept Qt alive after setup completes.
- Per-user quotas, bounded request sizes and remote action/file protections.
- Personal wake-word training recordings excluded; runtime wake-word models retained.
- Shweta avatar redistribution flag updated with the owner's confirmed permission;
  all other avatar metadata and binary model data were preserved.

The Python 3.12.0 frozen-code issue is documented in
[PyInstaller issue 8186](https://github.com/pyinstaller/pyinstaller/issues/8186).

## What the inviter still supplies

The local backend is configured privately in `.env.backend`; its owner-only local
invitation is under `beta-data/invites`. Neither is in the friends ZIP. Another PC
needs a deployed HTTPS URL and its own invitation token. Hosting was not provisioned,
consistent with the requested local-backend/deploy-ready scope. The Docker recipe is
included but Docker runtime was unavailable here and was not tested.

The executable is unsigned. Fresh physical-PC testing, real microphone playback/
capture, personal Spotify/email/Telegram setup and overnight soak testing remain
unverified. The Python dependency audit found no known advisories in audited entries,
but skipped the custom torchaudio build; it is not a native-DLL/browser-engine audit.
Optional companion-mode web assets also require internet access.

Read `PUBLIC_BETA_PRIVACY.md` and the included setup guide before inviting testers.
Keep installer backups and the extracted setup folder until rollback is no longer needed.
'''
    (root/'BETA_RELEASE_REPORT.md').write_text(text, encoding='utf-8')
    print('Wrote BETA_RELEASE_REPORT.md from completed release reports.')


if __name__ == '__main__':
    main()
