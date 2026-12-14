"""Packaged dependency/resource smoke test; no account calls or desktop actions."""
import importlib
import json
import os
import sys
import traceback
from pathlib import Path


def run():
    os.environ['SHWETA_BETA_MODE'] = '1'
    from config import RESOURCE_ROOT, PROJECT_ROOT
    report = {'frozen': bool(getattr(sys, 'frozen', False)), 'python': sys.version, 'checks': {}, 'errors': []}
    for module in ('torch', 'scipy.signal', 'sounddevice', 'soundfile', 'noisereduce',
                   'PyQt5.QtWebEngineWidgets', 'win32crypt', 'main'):
        try:
            importlib.import_module(module)
            report['checks'][module] = 'ok'
        except Exception as exc:
            report['errors'].append({'module': module, 'error': type(exc).__name__, 'detail': str(exc)[:250],
                                     'traceback': traceback.format_exc()})
    for relative in ('beta_assets/silero_vad.jit', 'assistant/ui/avatar/viewer.html',
                     'assistant/skills/wakeword_models'):
        report['checks'][relative] = (RESOURCE_ROOT / relative).exists()
        if not report['checks'][relative]:
            report['errors'].append({'resource': relative, 'error': 'missing'})
    try:
        from avatar_window import AVATAR_DIR
        assert (AVATAR_DIR / 'shweta.vrm').is_file()
        assert (AVATAR_DIR / 'viewer.html').is_file()
        assert (AVATAR_DIR / 'js/three.min.js').is_file()
        report['checks']['avatar_served_asset_paths'] = True
    except Exception:
        report['errors'].append({'module': 'avatar_assets', 'traceback': traceback.format_exc()})
    try:
        import torch
        model = torch.jit.load(str(RESOURCE_ROOT / 'beta_assets/silero_vad.jit'), map_location='cpu')
        model.eval()
        model.reset_states()
        report['checks']['vad_inference'] = 0 <= model(torch.zeros(512), 16000).item() <= 1
        if not report['checks']['vad_inference']:
            report['errors'].append({'error': 'invalid VAD output'})
    except Exception as exc:
        report['errors'].append({'module': 'vad', 'error': type(exc).__name__, 'detail': str(exc)[:250]})
    try:
        import numpy as np
        import noisereduce
        from scipy.signal import butter, sosfilt
        samples = np.zeros(16000, dtype=np.float32)
        filtered = sosfilt(butter(4, 100, fs=16000, output='sos'), samples)
        from assistant.voice_input import _denoise_spectral
        reduced = _denoise_spectral(filtered, 16000)
        assert len(reduced) == 16000 and np.isfinite(reduced).all()
        tone = (.1 * np.sin(2*np.pi*440*np.arange(16000)/16000)).astype(np.float32)
        reduced_tone = noisereduce.reduce_noise(y=tone, sr=16000)
        assert reduced_tone.shape == tone.shape and np.isfinite(reduced_tone).all()
        report['checks']['audio_processing'] = True
        from assistant.agent_system import MultiAgentBrain
        brain = MultiAgentBrain.__new__(MultiAgentBrain)
        for text, action in [('open youtube', 'open_youtube'), ('volume up', 'volume_up'),
                             ('Set a timer for five minutes.', 'set_timer'),
                             ('type karo five minutes', 'type_text')]:
            assert brain._fast_path(text, 'system')['action'] == action, text
        report['checks']['local_command_routing'] = True
    except Exception as exc:
        report['errors'].append({'module': 'audio_and_routing', 'error': type(exc).__name__,
                                 'traceback': traceback.format_exc()})
    destination = PROJECT_ROOT / 'beta-self-test.json'
    if '--self-test-output' in sys.argv:
        destination = Path(sys.argv[sys.argv.index('--self-test-output') + 1]).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding='utf-8')
    return int(bool(report['errors']))
