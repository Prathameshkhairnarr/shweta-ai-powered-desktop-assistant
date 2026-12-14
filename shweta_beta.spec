# Public beta packages only reviewed assets, never developer account data.
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
assets = [
    (str(ROOT / 'assistant/ui/avatar/shweta.vrm'), 'assistant/ui/avatar'),
    (str(ROOT / 'assistant/ui/avatar/js'), 'assistant/ui/avatar/js'),
    (str(ROOT / 'assistant/skills/wakeword_models'), 'assistant/skills/wakeword_models'),
    (str(ROOT / 'beta_assets'), 'beta_assets'),
]
assets += [(str(path), 'assistant/ui/avatar') for pattern in ('*.html', '*.vrma')
           for path in (ROOT / 'assistant/ui/avatar').glob(pattern)]
gesture = ROOT / 'hand_landmarker.task'
if gesture.exists():
    assets.append((str(gesture), '.'))
a = Analysis([str(ROOT / 'beta_main.py')], pathex=[str(ROOT), str(ROOT / 'assistant/ui')], binaries=[], datas=assets,
    hiddenimports=collect_submodules('assistant') + collect_submodules('agent') + [
        'torch', 'scipy.signal', 'noisereduce', 'win32crypt', 'pyttsx3.drivers.sapi5', 'avatar_window',
        'PyQt5.QtWebEngineWidgets', 'winsdk.windows.media.control'],
    hookspath=[], runtime_hooks=[str(ROOT / 'beta_hooks/runtime_native.py')], excludes=['jupyter', 'notebook', 'pytest', 'pip_audit',
    'fastapi', 'uvicorn', 'tensorflow', 'librosa', 'sklearn', 'pandas', 'matplotlib',
    '__main__'], noarchive=False)  # PyInstaller adds this internally; explicit keeps cache inputs stable.
# Training recordings are private development data. Keep the runtime models,
# including the Vosk model directory, but never collect raw voice examples.
a.datas = [entry for entry in a.datas if 'training_samples' not in entry[0].replace('\\', '/').split('/')]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='ShwetaBeta', debug=False,
    bootloader_ignore_signals=False, strip=False, upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='ShwetaBeta')
