# Shweta — Full Test Report (real-user style)
_Tested: 2026-11-22 · method: live runtime harness (brain, orchestrator, Spotify, lyrics, media session) + code audit of audio/UI paths._

> Jo cheezein main actually run karke measure kar saka wo ✅ **TESTED LIVE** hain. Jo audio sunna / avatar dekhna chahiye (mic, TTS sound, VRM visuals) wo ⚠️ **CODE-AUDIT ONLY** — tumhe apni aankh/kaan se confirm karna padega.

---

## 🔴 CRITICAL BUGS (fix ASAP)

### 1. "chrome band karo" app close NAHI karta ✅ TESTED
- **Input:** `chrome band karo` → **Output:** `"Koi active task nahi tha"` (kuch nahi hua).
- **Cause:** `agent/orchestrator.py:51` — `"cancel": [..., "band kar", ...]`. Har `"X band karo"` ko task-cancel samajhta hai, close_app nahi. Isliye koi bhi app voice se band nahi hoti.
- **Fix:** cancel pattern ko tighten karo — `"band kar"` tab hi cancel jab koi active task ho, warna close_app route karo. Ya `"<app> band karo"` ko pehle close_app par bhejo.

### 2. App-open pe JHOOTH bolti hai (hallucination) ✅ TESTED
- **Input:** `vscode kholo` → `action=none`, reply=`"VS Code khol diya, Prathamesh"` — **par VS Code khula hi nahi.**
- **Cause:** friend-agent reply mein action claim karti hai but `action` field blank. Music aur close ke liye `main.py` mein fallback hai, **app-open ke liye nahi.**
- **Fix:** `_process_input` mein ek fallback — agar reply "khol diya/open kar diya" bole aur action=none ho, toh reply se app-name nikaal ke `open_app` chala do.

### 3. Hardcoded Google STT key 🔒 ✅ FIXED (severity revised down)
- `assistant/voice_input.py` — key source mein hardcoded tha. **Par ye "public Chromium key" hai** (PROJECT_CONTEXT.md:102) — shared/public, teri personal billable credential NAHI. Isliye leak-risk kam hai aur rotate nahi ho sakti (tu owner nahi).
- **Done:** ab `GOOGLE_STT_KEY` env se override hota hai, public key fallback. Apni key chahiye reliability ke liye toh `.env` mein `GOOGLE_STT_KEY=` set kar do.
- **Caveat:** public key kabhi bhi throttle/block ho sakti hai — tab STT fail hoga. Apni key best.

---

## 🟠 HIGH — reliability / speed

### 4. Latency cliff: simple command bhi 8–9s ✅ FIXED
**Fix done:** fast-path mein app-opens (notepad/calculator/terminal/vscode/spotify/file-manager) aur system-info (battery/ram/storage/cpu/wifi) add kiye. Ab ye sab **0.00s** (pehle 8–9s). "ram ram bhai" jaisa greeting misfire nahi karta (vitals-cue gate laga).

_Original finding (reference):_
Measured (orchestrator path):
| Command | Time |
|---|---|
| notepad kholo | 0.41s ✅ |
| ek gaana bajao | 0.01s ✅ (fast-path) |
| screenshot le lo | 0.01s ✅ |
| **calculator kholo** | **9.14s** ❌ |
| **spotify kholo** | **8.21s** ❌ |
| **battery kitni hai** | **9.27s** ❌ |

- **Cause:** jab Groq 429 cooldown mein chala jaaye (neeche #5) aur Gemini slow ho, toh request freemodel/github par sequentially gir ke 8–9s leti hai. "Alexa-level" ka vaada yahan toot-ta hai.
- **Fix:** (a) fast-path expand karo — app-opens (`calculator/notepad/vscode/spotify/terminal/calc`), `get_battery/ram/storage/cpu/wifi` sab deterministic hain, inhe LLM se bachao. (b) sequential fallback par ek hard 4s budget lagao.

### 5. Groq free-tier 7000 ITPM → baar baar 429 → 1 ghante cooldown ✅ TESTED
- Live log: `429 ... ITPM Limit 7000, Used 6077` → provider 1hr ke liye disabled.
- System prompt ~2k tokens har call → 3–4 calls mein hi minute ka budget khatam.
- **Fix:** system prompt aur chhota karo (abhi bhi ~2k), ya Groq ko sirf short/fast-path-miss cases ke liye use karo, ya dev-tier.

### 6. Lyrics sync ✅ FIXED (winsdk installed)
- Pehle `media_session.available() = False` tha → approximate timer sync.
- **Done:** `winsdk` install kiya (+ requirements.txt mein add) → ab `available() = True`. Real Spotify position + pause-aware sync active ho gaya.
- Lyrics fetch pehle se perfect: `tum hi ho` → 45 synced lines, 0.53s. ✅
- **Final check (tera):** ek gaana bajaa ke dekh — lyrics ab gaane ke saath chalein aur pause pe ruk jaayein.

### 7. Spotify play = fixed screen-point double-click 🩹 ✅ TESTED
- Calibration `(0.4833, 0.4241)` — sirf current resolution/layout pe kaam karega. Resolution badla, window moved, ya Spotify UI update → galat jagah click.
- **Fix:** play button ko image-match (template) ya Spotify local Web API (`localhost:4381`) se dhoondo; fixed coords last resort rakho.

---

## 🟡 MEDIUM — polish

- **8. "mera naam X hai" persist nahi hota** ✅ — `action=none`, reply "yaad hai" bolti hai par `remember_user_info` call nahi hua. Naam actually save nahi ho raha.
- **9. Emotion shortcut collisions** — `_handle_special_commands` mein single word "happy/sad/think" turant emotion set kar deta hai; "main happy nahi hoon" jaisa vaakya bhi trigger kar sakta hai.
- **10. `main.py:739`** — `set_text, f"?? {reply}"` — `??` literal chip text leak (emoji encoding issue, dusri jagah bhi `?` dikh raha, e.g. banner `??`).
- **11. Bluetooth auto-sync heuristic** (`main.py:1362`) — keyword-intersection se mic↔speaker match; galat device pair kar sakta hai silently.
- **12. `_last_opened_app` sirf ek app yaad rakhta** — do app khole, pehli band karne ka fallback fail.

---

## ⚠️ CODE-AUDIT ONLY — tumhe khud verify karna hai

- **Mic / STT quality** — Silero VAD (threshold 0.45, 0.7s silence cutoff) + Google STT. 0.7s cutoff shayad jaldi kaat de dheere bolne walon ko. **Bolke test karo.**
- **TTS awaaz** — Murf Falcon "Pooja" primary → Polly "Aditi" → pyttsx3. Emotion→style mapping achha design hai. **Sunke confirm karo natural lagti hai ya robotic.**
- **Companion avatar (VRM)** — idle/walk/cursor-follow/drag/click-to-talk/lip-sync — localhost browser block ki wajah se main dekh nahi sakta. **Toggle ON karke dekho.**
- **Dock (serious mode)** — timer ring, approve card, vitals, now-playing — render verify karo.
- **Sit mode** — abhi bhi blocked: free sit `.vrma` nahi hai.

---

## ✅ JO ACHHA HAI (pros)

- **Fast-path brilliant** — common commands (gaana, volume, lock, youtube, time, weather, screenshot) **0.00–0.01s**, bilkul Alexa-level, zero LLM cost.
- **Multi-provider race + cooldown** — Gemini/Groq parallel, 429 pe graceful cooldown, freemodel/github fallback. Resilient design.
- **Lyrics engine** — lrclib synced fetch fast & accurate.
- **Hinglish intent** — "gaana bajao arijit singh ka", "screen lock kar do" sab sahi route.
- **Rich feature surface** — timers/reminders, slot-filling (food/flight), proactive, Telegram, daily briefing, screen-reading, emotion-styled TTS, dual UI modes, desktop companion. Bahut mature.
- **Shutdown/thread hygiene** — daemon threads, `_shutting_down` guards, wake-word health monitor + auto-restart.

## ❌ CONS (summary)
- Reliability provider-health par bahut depend karti hai (8–9s spikes).
- App close/open voice flow buggy (#1, #2).
- Leaked key (#3).
- Lyrics sync + Spotify click dono fragile (#6, #7).

---

## 📋 Recommended fix order
1. **#3 leaked key rotate** (security, abhi).
2. **#1 + #2** app close/open bugs (core UX toota hua).
3. **#6** `pip install winsdk` (1 command, lyrics theek).
4. **#4** fast-path expand (app-opens + system info) → latency fix.
5. **#5** Groq prompt trim / tier.
6. Baaki polish (#8–#12).
