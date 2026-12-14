"""Gateway boundary tests; provider traffic is always mocked."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from beta_backend.app import create_app


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []
        def upstream(request):
            self.calls.append(request)
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
        self.app = create_app(database=Path(self.tmp.name) / "quota.db",
            token_hashes={"tester": hashlib.sha256(b"beta-test-token").hexdigest()},
            transport=httpx.MockTransport(upstream))
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.auth = {"Authorization": "Bearer beta-test-token"}
        self.payload = {"messages": [{"role": "user", "content": "hello"}]}

    def test_unauthorized_never_reaches_provider(self):
        for headers in ({}, {"Authorization": "Bearer wrong"}):
            self.assertEqual(self.client.post('/v1/chat/completions', json=self.payload, headers=headers).status_code, 401)
        self.assertFalse(self.calls)

    @patch.dict('os.environ', {"GROQ_API_KEY": "owner-secret"})
    def test_provider_credentials_and_model_stay_server_side(self):
        response = self.client.post('/v1/chat/completions', headers=self.auth,
            json={**self.payload, "model": "attacker-model", "max_tokens": 100000})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('owner-secret', response.text)
        self.assertEqual(self.calls[0].headers['authorization'], 'Bearer owner-secret')
        self.assertNotIn(b'attacker-model', self.calls[0].content)
        self.assertIn(b'800', self.calls[0].content)

    @patch.dict('os.environ', {"GROQ_API_KEY": "owner-secret", "SHWETA_BETA_DAILY_LIMIT": "1"})
    def test_quota_is_enforced(self):
        self.assertEqual(self.client.post('/v1/chat/completions', json=self.payload, headers=self.auth).status_code, 200)
        self.assertEqual(self.client.post('/v1/chat/completions', json=self.payload, headers=self.auth).status_code, 429)
        self.assertEqual(len(self.calls), 1)

    def test_invalid_and_large_payloads_never_reach_provider(self):
        for payload in ([], {"messages": []}, {"messages": [{"role": "user", "content": "x" * 32001}]}):
            self.assertIn(self.client.post('/v1/chat/completions', json=payload, headers=self.auth).status_code, (400, 413))
        self.assertEqual(self.client.post('/v1/transcribe', content=b'bad audio', headers=self.auth).status_code, 400)
        self.assertFalse(self.calls)

    def test_session_validates_token_without_provider_call(self):
        self.assertEqual(self.client.get('/v1/session').status_code, 401)
        self.assertEqual(self.client.get('/v1/session', headers=self.auth).status_code, 200)
        self.assertFalse(self.calls)

    def test_vision_rejects_urls_and_malformed_images(self):
        response = self.client.post('/v1/vision', headers=self.auth,
            json={'prompt': 'describe', 'image_base64': 'https://example.com/image.jpg'})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.calls)

    def test_request_size_is_bounded(self):
        response = self.client.post('/v1/chat/completions', headers=self.auth,
            content=b'x' * (2 * 1024 * 1024 + 1))
        self.assertEqual(response.status_code, 413)
        self.assertFalse(self.calls)

    def test_silence_does_not_reach_provider_or_invent_command(self):
        import io, wave
        output = io.BytesIO()
        with wave.open(output, 'wb') as audio:
            audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(16000)
            audio.writeframes(b'\0\0' * 16000)
        response = self.client.post('/v1/transcribe', headers=self.auth, content=output.getvalue())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'text': ''})
        self.assertFalse(self.calls)

    @patch.dict('os.environ', {'GEMINI_API_KEY': 'test-server-only-key'})
    def test_gemini_vision_gateway_uses_fixed_provider_and_normalizes_reply(self):
        import base64
        import json
        calls = []
        def upstream(request):
            calls.append(request)
            return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'black square'}]}}]})
        app = create_app(database=Path(self.tmp.name)/'vision.db',
            token_hashes={'tester': hashlib.sha256(b'beta-test-token').hexdigest()},
            transport=httpx.MockTransport(upstream))
        with TestClient(app) as client:
            response = client.post('/v1/vision', headers=self.auth, json={
                'prompt': 'describe', 'image_base64': base64.b64encode(b'\xff\xd8\xfftest\xff\xd9').decode(),
                'url': 'https://attacker.invalid', 'model': 'attacker-model'})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['choices'][0]['message']['content'], 'black square')
        self.assertEqual(calls[0].url.host, 'generativelanguage.googleapis.com')
        self.assertEqual(calls[0].headers['x-goog-api-key'], 'test-server-only-key')
        self.assertNotIn('test-server-only-key', response.text)
        self.assertNotIn('attacker', str(calls[0].url))


if __name__ == '__main__':
    unittest.main()
