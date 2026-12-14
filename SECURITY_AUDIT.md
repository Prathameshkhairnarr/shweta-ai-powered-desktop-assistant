# Shweta security audit (13 Dec 2026)

Scope: current Python source, desktop action dispatch, Telegram remote control, file handling, local avatar server, and selected runtime logs. Tests used harmless command strings or mocks. No destructive action, email, message, file transfer, or credential use was performed. Dependency vulnerability scanning and live Telegram testing were not completed.

## Fix status (13 Dec 2026)

- Telegram auto-authorization removed. Only the ID configured locally in `.env` is accepted.
- Telegram's direct action path now requires an action-specific confirm/cancel button for every action marked HIGH risk in the registered desktop metadata. The prior Telegram denylist still blocks its five prohibited actions. High-risk actions remain available after authenticated confirmation.
- `run_command` now uses exact commands and `shell=False`; echo output is handled without invoking a shell. Unknown app names are validated and resolved to Start Menu shortcuts or PATH executables without a shell. The `close_app` fallback also passes a fixed argument list without a shell.
- Telegram uploads reject separators, drive syntax, control characters, path escapes, and existing target files.
- Log output redacts configured secrets; invalid Telegram token exceptions are caught before their token-bearing traceback reaches stderr. The exposed token was redacted from 18 existing local log files, and a follow-up scan found zero remaining copies under `logs/`. Rotate the rejected token through Telegram BotFather; local code cannot perform that account action.
- `security_fix_tests.py` and `command_latency_tests.py`: 18 tests passed. Source app restarted and reached ready state (PID 10592), with no fatal startup error or Telegram-token pattern in fresh logs. Live Telegram operation remains unavailable until a valid token is configured.
- One-click local rollback: `ROLLBACK_SECURITY_FIX.cmd`, restoring the exact pre-fix files from `.rollback/security-fix-20261213`.

## Critical

1. **Telegram account takeover** — `assistant/channels/telegram_bot.py:177-198,244-266`. Both `/start` and ordinary messages from an unauthorized sender overwrite `TELEGRAM_ALLOWED_USER_ID` in `.env` and set `self.allowed_id` to the sender. Any person who can reach the bot can take control. An isolated mocked `/start` test changed `allowed_id` from `111` to unauthorized sender `222`, without contacting Telegram or touching `.env`. Live Telegram validation was unavailable because the current token is rejected. **Fix:** remove auto-authorization from public handlers; require a preconfigured user ID and reject all others. Provisioning must occur locally through a separate authenticated setup flow.
2. **Remote high-risk action confirmation bypass** — `assistant/channels/telegram_bot.py:271-333`, `agent/tools/desktop.py:77-82,104-108,158-159,201`, `agent/loop.py:219-235`. Telegram executes `desktop_action` directly. Its denylist covers only five names, while agent metadata marks file deletion, clearing notes, email, and outbound messages HIGH risk. An isolated test mocked the brain response as `clear_notes` and observed `desktop_action('clear_notes', {})` called without an approval step. No notes were touched. **Fix:** enforce a shared action authorization policy at `DesktopController.execute` or before every caller, with authenticated, action-specific confirmation for high-risk remote requests.

## High

3. **Shell command injection through the supposed safe command list** — `assistant/skills/system.py:263-306`. Prefix matching accepts `echo SECURITY_AUDIT_MARKER & echo SECOND_MARKER`; the second harmless command was observed executing. `shell=True` interprets metacharacters after an allowed prefix. **Fix:** parse an exact command and argument schema; call executables with `shell=False`. Never interpolate a free-form command string into a shell.
4. **Shell command injection through unknown app names** — `assistant/skills/apps.py:224-313`. Mocked launcher call for `auditapp\" & echo AUDIT_MARKER & rem \"` produced `start \"\" \"auditapp\" & echo audit_marker & rem \"\"` with `shell=True`. No command was executed during this test. **Fix:** resolve known apps and installed shortcuts to concrete executable paths, reject shell metacharacters, and launch with argument arrays and `shell=False`.
5. **Telegram upload path escape** — `assistant/channels/telegram_bot.py:660-690`. The client-supplied document filename is appended directly to Desktop. `../outside.txt` resolves outside Desktop; an absolute Windows path replaces Desktop entirely. Path construction was verified without writing a file. **Fix:** use a strict basename, reject absolute paths and `..`, resolve the final path and require it to stay inside the destination; set a size limit and handle collisions safely.
6. **Telegram credential exposed in logs** — runtime exception for invalid Telegram token included the full token in `logs/latency-060.log`. This is a current log observation, not a source-code-only suspicion. **Fix:** rotate the token, redact it from exception logs, and restrict or remove existing copies of those logs. Never paste token values into reports.

## Medium / defense in depth

7. **File safety policy narrower than its message suggests** — `assistant/skills/files.py:68-88`. `_is_safe_path` blocks selected system roots but allows arbitrary non-system paths, including outside the home directory. This may be intentional for desktop voice control, but is inappropriate as the sole boundary for remote actions. **Fix:** define separate local and remote file scopes; restrict remote writes, moves, deletes, and reads to explicit directories.
8. **Telegram file send check/open race** — `assistant/channels/telegram_bot.py:451-466`. The path is validated, then reopened by name; a local process could replace it between those steps. No exploitation test was performed. **Fix:** open once, validate the opened file identity/real path, and send using that handle. Prioritize after the direct remote access issues.
9. **Unpinned dependencies and incomplete package audit** — `requirements.txt`. Most packages have no version bounds, and the few bounds are minimum versions only. Reinstalling can silently change the dependency set. `pip_audit` is not installed in the project environment, so known-vulnerability status of the installed versions is **not verified**. **Fix:** lock tested versions and run a vulnerability scan in CI and on the installed environment.

## Checks that did not yield a confirmed finding

- Avatar HTTP server binds to `127.0.0.1` (`assistant/ui/avatar_window.py:55-61`). It is not externally bound by this code.
- Avatar server uses `SimpleHTTPRequestHandler` to serve the avatar directory without authentication. Other local processes can read those public UI/VRM assets, but this directory contains no obvious credential files in the reviewed file list. This was not classified as a remote exposure.
- Telegram file-send path uses `Path.resolve()` to keep ordinary symlinks outside safe folders from passing (`assistant/channels/telegram_bot.py:90-132`).
- ZIP extraction validates the destination (`assistant/skills/files.py:529-557`); Python `zipfile.extractall` sanitizes archive member paths. No ZIP traversal was demonstrated.
- Agent loop has a high-risk confirmation gate (`agent/loop.py:219-235`); the direct Telegram route is the gap.

## Recommended order

1. Disable Telegram auto-authorization and rotate/redact the exposed bot token.
2. Route all Telegram actions through one shared high-risk approval policy.
3. Remove both shell-string launch paths.
4. Validate Telegram upload filenames and restrict remote file scope.
5. Add focused regression tests for these boundaries, then repeat the audit against a running bot and scan dependencies.
