"""Google fallback credential regressions; no microphone or real API traffic."""
import ast
import os
import re
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from assistant import voice_input


class GoogleSpeechSecurityTests(unittest.TestCase):
    def setUp(self):
        self.voice = voice_input.VoiceInput.__new__(voice_input.VoiceInput)
        self.environment = patch.dict(os.environ, {'SHWETA_BETA_MODE': '0'})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_source_has_no_embedded_google_api_key(self):
        tree = ast.parse(Path(voice_input.__file__).read_text(encoding='utf-8'))
        pattern = re.compile('AI' + r'za[0-9A-Za-z_-]{35}')
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                self.assertIsNone(pattern.search(node.value))

    def test_missing_key_skips_request(self):
        with patch.object(voice_input, 'GOOGLE_STT_KEY', ''), patch.object(voice_input.requests, 'post') as post:
            self.assertIsNone(self.voice._google_stt(b'fixture'))
            post.assert_not_called()

    def test_configured_key_preserves_transcription(self):
        response = Mock(status_code=200)
        response.json.return_value = {'results': [{'alternatives': [{'transcript': 'open youtube'}]}]}
        with patch.object(voice_input, 'GOOGLE_STT_KEY', 'non-secret-fixture-key'), \
                patch.object(voice_input.requests, 'post', return_value=response) as post:
            self.assertEqual(self.voice._google_stt(b'fixture'), 'open youtube')
            self.assertIn('non-secret-fixture-key', post.call_args.args[0])
            self.assertEqual(post.call_args.kwargs['timeout'], voice_input.STT_TIMEOUT)

    def test_provider_failure_logs_do_not_expose_key(self):
        key = 'non-secret-fixture-key'
        for response, failure in ((Mock(status_code=403, text=key), None),
                                  (None, RuntimeError('request failed ?key=' + key))):
            with patch.object(voice_input, 'GOOGLE_STT_KEY', key), \
                    patch.object(voice_input.requests, 'post', return_value=response, side_effect=failure), \
                    self.assertLogs(voice_input.logger, level='WARNING') as captured:
                self.assertIsNone(self.voice._google_stt(b'fixture'))
            self.assertNotIn(key, '\n'.join(captured.output))

    def test_beta_mode_never_calls_direct_google_fallback(self):
        with patch.dict(os.environ, {'SHWETA_BETA_MODE': '1'}), \
                patch.object(voice_input, 'GOOGLE_STT_KEY', 'non-secret-fixture-key'), \
                patch.object(voice_input.requests, 'post') as post:
            self.assertIsNone(self.voice._google_stt(b'fixture'))
            post.assert_not_called()


if __name__ == '__main__':
    unittest.main()
