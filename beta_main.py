"""Public beta entrypoint: user-scoped settings and owner-hosted access."""
import os
import sys
from pathlib import Path


def main():
    os.environ["SHWETA_BETA_MODE"] = "1"
    # Never reuse developer credentials from a shell or an activation bundle.
    for name in ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GITHUB_TOKEN",
                 "FREEMODEL_API_KEY", "MURF_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                 "AWS_SESSION_TOKEN", "TELEGRAM_BOT_TOKEN"):
        os.environ.pop(name, None)
    if '--self-test' in sys.argv:
        from beta_self_test import run
        raise SystemExit(run())
    import torch  # Must precede Qt DLL loading on Windows.
    from PyQt5.QtCore import QLockFile
    data = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "ShwetaBeta"
    data.mkdir(parents=True, exist_ok=True)
    instance_lock = QLockFile(str(data / 'instance.lock'))
    if not instance_lock.tryLock(100):
        return  # A second launch must not compete for microphone/server resources.
    from assistant.beta_setup import configure
    if not configure():
        return
    # Only reviewed generic command clips are shipped; user audio is never bundled.
    import shutil
    resource = Path(__file__).resolve().parent / 'beta_assets' / 'voice_cache'
    cache = data / 'cache' / 'tts_cache'
    cache.mkdir(parents=True, exist_ok=True)
    for clip in resource.glob('*.mp3'):
        target = cache / clip.name
        if not target.exists():
            shutil.copyfile(clip, target)
    os.chdir(data)
    from main import main as run_assistant
    run_assistant()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
