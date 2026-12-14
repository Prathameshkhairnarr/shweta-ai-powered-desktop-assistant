# Shweta friends beta

This Windows x64 package keeps the Shweta avatar and local command routing. Speech
recognition, generated voice and AI requests use the invitation owner's backend.
Provider keys are not included. Windows protects each user's saved beta token.

The build uses Python 3.12.13 to avoid a Python 3.12.0 frozen-code bug, loads the
Torch native dependency before Qt, and carries the local VAD model. The installer
checks every application file before copying. Installation never auto-starts Shweta.

`UNDO_INSTALL.cmd` restores the preceding installation, or undoes a fresh install,
while preserving user data. Keep the extracted package folder and its install state.

The owner must supply an accessible HTTPS backend URL and your personal invitation
token. A locally running backend on the owner's PC is not reachable via localhost
from your PC. This release does not deploy hosting or create paid provider accounts.

Known limits: unsigned executable; no fresh physical-PC, noisy-microphone or overnight
soak certification. Account integrations are not preconnected. Review the included
test report for actual coverage. This is a friends beta, not a zero-bug guarantee.
