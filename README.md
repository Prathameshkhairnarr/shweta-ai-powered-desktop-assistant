<!-- ╔══════════════════════════════════════════════════════════════════╗ -->
<!-- ║                      SHWETA AI  •  README                          ║ -->
<!-- ╚══════════════════════════════════════════════════════════════════╝ -->

<div align="center">

<!-- ░░ ANIMATED HEADER BANNER ░░ -->
<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&color=0:7F00FF,50:00C9FF,100:00FFA3&height=230&section=header&text=SHWETA%20AI&fontSize=78&fontColor=ffffff&animation=fadeIn&fontAlignY=36&desc=Your%20Voice-First%20AI%20Desktop%20Companion&descAlignY=58&descSize=20" />

<!-- ░░ TYPING INTRO ░░ -->
<a href="https://github.com/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=24&pause=1000&color=00C9FF&center=true&vCenter=true&width=820&lines=Namaste!+Main+Shweta+hoon+%F0%9F%91%8B;A+3D+VRM+avatar+that+actually+talks+back;Voice-controlled+%7C+100%2B+desktop+actions;Local+commands+%7C+Owner-hosted+AI;Built+in+Hinglish%2C+for+India+%F0%9F%87%AE%F0%9F%87%B3" alt="Typing SVG" />
</a>

<br/>

<!-- ░░ TOP BADGES ░░ -->
<p>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white" />
  <img src="https://img.shields.io/badge/UI-PyQt5%20%2B%20VRM%20Avatar-41CD52?style=for-the-badge&logo=qt&logoColor=white" />
  <img src="https://img.shields.io/badge/Voice-Hinglish%20%F0%9F%97%A3%EF%B8%8F-FF6B6B?style=for-the-badge" />
  <img src="https://img.shields.io/badge/License-All%20Rights%20Reserved-important?style=for-the-badge" />
</p>

<!-- ░░ REPO STAT BADGES ░░ -->
<p>
  <img src="https://img.shields.io/github/stars/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=social" />
  <img src="https://img.shields.io/github/forks/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=social" />
  <img src="https://img.shields.io/github/last-commit/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=flat-square&color=blueviolet" />
  <img src="https://img.shields.io/github/repo-size/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=flat-square&color=blue" />
</p>

<!-- Quick navigation -->
<p>
  <a href="#friends-setup">Friends setup</a> &nbsp;•&nbsp;
  <a href="#local-behavior-and-account-setup">Features</a> &nbsp;•&nbsp;
  <a href="#owner-backend">Backend</a> &nbsp;•&nbsp;
  <a href="#build-and-verification">Build &amp; tests</a> &nbsp;•&nbsp;
  <a href="#revert-development-changes">Rollback</a> &nbsp;•&nbsp;
  <a href="#license">License</a>
</p>
</div>

Shweta is a Windows voice assistant with a 3D avatar, Hindi/Hinglish commands,
local desktop actions and online AI/voice services. The current distribution is
an invitation-only friends beta. It is not an Alexa/Siri replacement certification.

## Friends setup

Use the verified ZIP in `release_beta`, extract it completely, and read
`START_HERE.txt`. `INSTALL_BETA.cmd` installs without starting the assistant.
The inviter supplies an HTTPS backend URL and a personal beta token. Installing
alone does not provision hosting. A localhost URL only works on the same PC.

Keep the extracted setup folder. `UNDO_INSTALL.cmd` restores the preceding version
or undoes a fresh installation while preserving user data. Connection settings,
logs and cached replies live under `%LOCALAPPDATA%\ShwetaBeta`.

The beta routes speech recognition/chat through Groq, generated voice through
Murf, and optional screen reading through Gemini (or the configured alternative).
The owner pays provider costs. Provider keys and developer accounts are not shipped.
See `PUBLIC_BETA_PRIVACY.md` and `beta_backend/README.md`.

## Local behavior and account setup

Common desktop commands use deterministic local routing after transcription;
AI handles requests that need it. Examples include opening apps, volume controls,
time/date, timers, typing and notes. The command registry currently has 136 desktop
handlers and 133 metadata actions. This inventory is not a claim that every external
account or desktop action has been exercised on every PC.

Spotify, email, Telegram and browser-account features require the tester's own
configuration. Local wake detection/VAD assets are bundled. Internet remains
necessary for cloud transcription and generated replies. The avatar remains Shweta,
credited to iMGokuu; the permission record is in `beta_assets/AVATAR_PERMISSION.md`.

## Owner backend

`prepare_beta_backend.py` prepares private local configuration from existing owner
keys without printing them. It refuses to replace `.env.backend`. The generated
local invitation is in `beta-data/invites/owner-local.json`; never send that folder
or `.env.backend` with the desktop package. `START_BETA_BACKEND.cmd` starts only the
loopback backend. It does not launch the assistant.

For another PC, deploy the gateway behind HTTPS and create a separate token for
each friend. Docker configuration and pinned dependencies are in `beta_backend`.
Hosting and Docker runtime have not been deployed/tested here. Backend quotas and
per-user token revocation limit invitation access; no billing system is included.

## Build and verification

The packaged build uses isolated Python 3.12.13 under `.beta-python` and patched
packages in `.beta-tools`; the working `.venv312` environment is preserved.
`beta-runtime-lock.txt` records the effective package inventory, not a verified
clean-machine installation recipe.

Run `build_public_beta.ps1`, then `verify_public_beta.ps1` for the offline packaged
self-test, then `package_public_beta.py` with the isolated build Python/dependencies.
The build checks current source against the EXE archive and scans embedded code
for configured owner credentials. Packaging requires matching passing EXE reports,
scans private runtime files, writes SHA-256 manifests and tests the ZIP CRC.

The offline self-test imports dependencies, runs synthetic audio/VAD processing and
checks local routing. It does not start the normal UI, microphone or desktop actions.
`security_fix_tests.py`, `command_latency_tests.py`, `beta_backend_tests.py`,
`beta_readiness_tests.py` and `beta_install_tests.py` cover regressions. Test evidence
is under `logs` and selected results accompany the release.

The shipped installer is the tested PowerShell/CMD package. `installer_beta.iss`
is an optional Inno Setup recipe, not the verified release installer.

## Revert development changes

`ROLLBACK_PUBLIC_BETA.cmd` restores the 581 original source/asset files saved before
beta work. `rollback-public-beta.ps1 -CheckOnly` checks that snapshot without changing
anything. Newly added beta tools, private backend settings and release artifacts stay
separate. Neither rollback command automatically launches Shweta.

## Limits

The executable is unsigned. Fresh physical-PC testing, real noisy microphone tests,
connected-account end-to-end tests and overnight soak testing remain outside the
completed offline checks. Dependency scanning reports known Python-package advisories;
it does not certify every native DLL, browser engine or external service. Read the
release report for concrete results instead of assuming zero bugs.

## License

Copyright © 2026 Prathamesh Ravindra Khairnar. All rights reserved.

This project is publicly visible for viewing and evaluation only. No permission is
granted to copy, modify, distribute, or use it commercially without prior written
permission. See [LICENSE](LICENSE) for details.
