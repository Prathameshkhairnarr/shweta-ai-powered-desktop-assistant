import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant.beta_client import credentials
from assistant.secure_file_io import open_checked, opened_path, remote_paths_allowed


class BetaReadinessTests(unittest.TestCase):
    def test_denoiser_preserves_silence_and_falls_back_on_invalid_output(self):
        import numpy as np
        from assistant.voice_input import _denoise_spectral
        silence = np.zeros(16000, dtype=np.float32)
        with patch('noisereduce.reduce_noise') as reduce:
            self.assertTrue(np.array_equal(_denoise_spectral(silence, 16000), silence))
            reduce.assert_not_called()
        tone = np.full(16000, .01, dtype=np.float32)
        with patch('noisereduce.reduce_noise', return_value=np.full(16000, np.nan)):
            self.assertTrue(np.array_equal(_denoise_spectral(tone, 16000), tone))
        with patch('noisereduce.reduce_noise', return_value=np.zeros(2)):
            self.assertTrue(np.array_equal(_denoise_spectral(tone, 16000), tone))

    def test_beta_credentials_reject_remote_http_and_url_credentials(self):
        for url in ('http://example.com', 'https://user:pass@example.com',
                    'https://example.com?token=x', 'file:///tmp/service'):
            with patch.dict(os.environ, {'SHWETA_BETA_URL': url, 'SHWETA_BETA_TOKEN': 't' * 32}):
                with self.assertRaises(ValueError):
                    credentials()

    def test_beta_credentials_allow_local_and_https(self):
        for url in ('http://127.0.0.1:8787', 'https://beta.example.com'):
            with patch.dict(os.environ, {'SHWETA_BETA_URL': url, 'SHWETA_BETA_TOKEN': 't' * 32}):
                self.assertEqual(credentials(), (url, 't' * 32))

    def test_open_checked_validates_actual_handle_and_size(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'sample.txt'
            path.write_bytes(b'hello')
            def allow(name):
                return Path(name).resolve() == path.resolve(), ''
            with open_checked(path, allow, 10) as stream:
                self.assertEqual(opened_path(stream).resolve(), path.resolve())
                self.assertEqual(stream.read(), b'hello')
            with self.assertRaises(PermissionError):
                open_checked(path, allow, 2)
            with self.assertRaises(PermissionError):
                open_checked(path, lambda _: (False, 'denied'), 10)

    def test_packaged_vad_loads_without_torch_hub(self):
        import torch
        model = torch.jit.load('beta_assets/silero_vad.jit', map_location='cpu')
        model.eval()
        model.reset_states()
        probability = model(torch.zeros(512), 16000).item()
        self.assertTrue(0 <= probability <= 1)

    def test_remote_file_scope_preserves_allowed_folders(self):
        from assistant.skills import files
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            desktop = base / 'Desktop'
            desktop.mkdir()
            with patch.object(files, 'DESKTOP', desktop):
                self.assertTrue(remote_paths_allowed('create_file', {'filename': 'note.txt'}, [desktop]))
                self.assertFalse(remote_paths_allowed('create_file', {'filename': '../outside.txt'}, [desktop]))
                self.assertFalse(remote_paths_allowed('create_file', {'filename': 123}, [desktop]))
                self.assertTrue(remote_paths_allowed('get_time', {}, [desktop]))

    def test_release_scanner_finds_private_files_and_credentials(self):
        from beta_release_check import check
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / '.env').write_text('private', encoding='utf-8')
            (root / 'asset.bin').write_bytes(b'prefix-secret-test-token-suffix')
            result = check(root, [b'secret-test-token'])
            self.assertEqual(len(result['findings']), 2)
            training = root/'wakeword_models/training_samples'
            training.mkdir(parents=True)
            (training/'sample.wav').write_bytes(b'private voice fixture')
            self.assertEqual(len(check(root, [b'secret-test-token'])['findings']), 3)

    def test_spoken_number_timers_stay_local(self):
        from assistant.agent_system import MultiAgentBrain
        brain = MultiAgentBrain.__new__(MultiAgentBrain)
        for text, seconds in [('Set a timer for five minutes.', 300),
                              ('पांच मिनट का टाइमर लगाओ', 300),
                              ('set a timer for forty five minutes', 2700)]:
            result = brain._fast_path(text, 'system')
            self.assertEqual(result['action'], 'set_timer')
            self.assertEqual(result['params']['seconds'], seconds)
        literal = brain._fast_path('type karo five minutes', 'system')
        self.assertEqual(literal['params']['text'], 'five minutes')


if __name__ == '__main__':
    unittest.main()
