"""Single-worker beta gateway. Provider keys never leave this service."""
import hashlib
import base64
import io
import wave
import hmac
import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from contextlib import closing

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response

MAX_BODY = 2 * 1024 * 1024


def create_app(*, database=None, token_hashes=None, transport=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    hashes = token_hashes if token_hashes is not None else json.loads(
        os.getenv("SHWETA_BETA_TOKEN_HASHES", "{}"))
    db_path = str(database or os.getenv("SHWETA_BETA_DATABASE", "beta-data/quota.sqlite3"))
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS usage (user TEXT, day TEXT, minute INTEGER, calls INTEGER, burst INTEGER, PRIMARY KEY(user, day))")
    slots = threading.BoundedSemaphore(4)

    def authorize(request):
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer ") or len(header) > 512:
            raise HTTPException(401, "Beta access token required")
        digest = hashlib.sha256(header[7:].encode()).hexdigest()
        user = next((name for name, hashed in hashes.items()
                     if isinstance(hashed, str) and hmac.compare_digest(digest, hashed)), None)
        if user is None:
            raise HTTPException(401, "Invalid beta access token")
        return user

    def charge(user):
        day = time.strftime("%Y-%m-%d", time.gmtime())
        minute = int(time.time() // 60)
        with closing(sqlite3.connect(db_path, timeout=5)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT minute,calls,burst FROM usage WHERE user=? AND day=?", (user, day)).fetchone()
            calls = row[1] if row else 0
            burst = row[2] if row and row[0] == minute else 0
            if calls >= int(os.getenv("SHWETA_BETA_DAILY_LIMIT", "200")) or burst >= 20:
                raise HTTPException(429, "Beta usage limit reached")
            conn.execute("INSERT OR REPLACE INTO usage VALUES (?,?,?,?,?)", (user, day, minute, calls + 1, burst + 1))

    async def body(request):
        chunks = bytearray()
        async for chunk in request.stream():
            chunks.extend(chunk)
            if len(chunks) > MAX_BODY:
                raise HTTPException(413, "Request too large")
        return bytes(chunks)

    async def upstream(path, **kwargs):
        key = os.getenv("GROQ_API_KEY", "")
        if not key:
            raise HTTPException(503, "Service not configured")
        if not slots.acquire(blocking=False):
            raise HTTPException(429, "Service busy")
        try:
            async with httpx.AsyncClient(timeout=12, transport=transport) as client:
                response = await client.post("https://api.groq.com/openai/v1/" + path,
                    headers={"Authorization": "Bearer " + key}, **kwargs)
            if response.status_code != 200:
                raise HTTPException(503, "Voice/AI provider unavailable")
            return JSONResponse(response.json())
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "Voice/AI provider unavailable") from None
        finally:
            slots.release()

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "shweta-beta"}

    @app.get("/v1/session")
    async def session(request: Request):
        authorize(request)
        return {"status": "authorized"}

    @app.post("/v1/speech")
    async def speech(request: Request):
        user = authorize(request)
        try:
            payload = json.loads(await body(request))
        except (ValueError, UnicodeError):
            raise HTTPException(400, "Invalid JSON") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("text"), str) or not 1 <= len(payload["text"]) <= 1000:
            raise HTTPException(400, "Text must contain 1-1000 characters")
        locale = payload.get("locale", "hi-IN")
        style = payload.get("style", "Conversational")
        if locale not in ("hi-IN", "en-IN", "mr-IN") or style not in ("Conversational", "Cheerful", "Excited", "Sad", "Angry", "Calm", "Narration"):
            raise HTTPException(400, "Unsupported voice settings")
        key = os.getenv("MURF_API_KEY", "")
        if not key:
            raise HTTPException(503, "Voice service not configured")
        charge(user)
        if not slots.acquire(blocking=False):
            raise HTTPException(429, "Service busy")
        try:
            async with httpx.AsyncClient(timeout=10, transport=transport) as client:
                result = await client.post("https://in.api.murf.ai/v1/speech/stream",
                    headers={"api-key": key}, json={"voiceId": "Pooja", "model": "falcon-2.1",
                    "format": "MP3", "text": payload["text"], "locale": locale, "style": style})
            if result.status_code != 200 or not result.content or len(result.content) > 5 * 1024 * 1024:
                raise HTTPException(503, "Voice provider unavailable")
            return Response(result.content, media_type="audio/mpeg")
        except httpx.HTTPError:
            raise HTTPException(503, "Voice provider unavailable") from None
        finally:
            slots.release()

    @app.post("/v1/vision")
    async def vision(request: Request):
        user = authorize(request)
        try:
            payload = json.loads(await body(request))
            prompt = payload['prompt']
            encoded = payload['image_base64']
            if not isinstance(prompt, str) or not 1 <= len(prompt) <= 8000 or not isinstance(encoded, str):
                raise ValueError()
            image = base64.b64decode(encoded, validate=True)
            if not 1 <= len(image) <= 1024 * 1024 or not image.startswith(b'\xff\xd8\xff'):
                raise ValueError()
        except (ValueError, UnicodeError, KeyError, TypeError):
            raise HTTPException(400, "A bounded JPEG image and text prompt are required") from None
        key = os.getenv('FREEMODEL_API_KEY', '')
        gemini_key = os.getenv('GEMINI_API_KEY', '')
        if not key and not gemini_key:
            raise HTTPException(503, 'Screen-reading service not configured')
        charge(user)
        if not slots.acquire(blocking=False):
            raise HTTPException(429, 'Service busy')
        try:
            async with httpx.AsyncClient(timeout=15, transport=transport) as client:
                if gemini_key:
                    model = os.getenv('SHWETA_VISION_MODEL', 'gemini-flash-lite-latest')
                    # Server configuration controls the model; clients cannot choose URLs.
                    if not all(c.isalnum() or c in '-_.' for c in model):
                        raise HTTPException(503, 'Invalid vision service configuration')
                    result = await client.post(
                        'https://generativelanguage.googleapis.com/v1beta/models/' + model + ':generateContent',
                        headers={'x-goog-api-key': gemini_key}, json={
                            'contents': [{'parts': [{'text': prompt},
                                {'inline_data': {'mime_type': 'image/jpeg', 'data': encoded}}]}],
                            'generationConfig': {'maxOutputTokens': 400}})
                    if result.status_code != 200:
                        raise HTTPException(503, 'Screen-reading provider unavailable')
                    candidates = result.json().get('candidates', [])
                    parts = candidates[0].get('content', {}).get('parts', []) if candidates else []
                    text = ''.join(part.get('text', '') for part in parts)
                    if not text:
                        raise HTTPException(503, 'Screen-reading provider returned no text')
                    return JSONResponse({'choices': [{'message': {'role': 'assistant', 'content': text}}]})
                result = await client.post('https://freemodel.in/v1/chat/completions',
                    headers={'Authorization': 'Bearer ' + key}, json={
                        'model': os.getenv('FREEMODEL_MODEL', 'gpt-5.6-sol'),
                        'messages': [{'role': 'user', 'content': [
                            {'type': 'text', 'text': prompt},
                            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + encoded}}
                        ]}], 'max_tokens': 400, 'temperature': 0.3})
            if result.status_code != 200:
                raise HTTPException(503, 'Screen-reading provider unavailable')
            return JSONResponse(result.json())
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, 'Screen-reading provider unavailable') from None
        finally:
            slots.release()

    @app.post("/v1/chat/completions")
    async def chat(request: Request):
        user = authorize(request)
        try:
            payload = json.loads(await body(request))
        except (ValueError, UnicodeError):
            raise HTTPException(400, "Invalid JSON") from None
        if not isinstance(payload, dict):
            raise HTTPException(400, "Invalid request")
        messages = payload.get("messages")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 30:
            raise HTTPException(400, "Invalid messages")
        if any(not isinstance(m, dict) or m.get("role") not in ("system", "user", "assistant")
               or not isinstance(m.get("content"), str) for m in messages):
            raise HTTPException(400, "Text messages required")
        if sum(len(m["content"]) for m in messages) > 32000:
            raise HTTPException(413, "Conversation too long")
        charge(user)
        data = {"model": os.getenv("SHWETA_CHAT_MODEL", "qwen/qwen3.8-27b"),
                "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
                "max_tokens": 800, "temperature": 0.3, "stream": False}
        if payload.get("response_format") == {"type": "json_object"}:
            data["response_format"] = {"type": "json_object"}
        return await upstream("chat/completions", json=data)

    @app.post("/v1/transcribe")
    async def transcribe(request: Request):
        user = authorize(request)
        audio = await body(request)
        if len(audio) < 44 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
            raise HTTPException(400, "WAV audio required")
        try:
            with wave.open(io.BytesIO(audio), 'rb') as wav:
                if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != 'NONE':
                    raise ValueError()
                if wav.getframerate() not in (8000, 16000, 22050, 24000, 44100, 48000):
                    raise ValueError()
                if not 0 < wav.getnframes() / wav.getframerate() <= 30:
                    raise ValueError()
                pcm = wav.readframes(wav.getnframes())
                if len(pcm) != wav.getnframes() * 2:
                    raise ValueError()
        except (wave.Error, EOFError, ValueError):
            raise HTTPException(400, 'Mono 16-bit PCM WAV up to 30 seconds required') from None
        if not any(pcm):
            return {"text": ""}  # Digital silence must not turn prompt hints into commands.
        charge(user)
        return await upstream("audio/transcriptions", files={"file": ("audio.wav", audio, "audio/wav")},
            data={"model": "whisper-large-v3-turbo", "language": "hi", "response_format": "json",
                "temperature": "0", "prompt": (
                    "श्वेता से हिंदी और हिंग्लिश में बातचीत और कमांड। उदाहरण: "
                    "श्वेता यूट्यूब खोलो, ओपन यूट्यूब, गूगल खोलो, "
                    "कैलकुलेटर खोलो, नोटपैड खोलो, क्रोम खोलो, स्पॉटिफाई खोलो, "
                    "वॉल्यूम बढ़ा दो, वॉल्यूम कम करो, टाइम बताओ, डेस्कटॉप दिखाओ, "
                    "पांच मिनट का टाइमर लगाओ। "
                    "Shweta open YouTube. Open calculator. Open Notepad. Open Google. "
                    "Open Chrome. Volume up. Volume down. Show desktop. What time is it? "
                    "Set a timer for five minutes.")})

    return app
