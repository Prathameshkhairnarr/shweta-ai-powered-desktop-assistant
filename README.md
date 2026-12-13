<!-- ╔══════════════════════════════════════════════════════════════════╗ -->
<!-- ║                      SHWETA AI  •  README                          ║ -->
<!-- ╚══════════════════════════════════════════════════════════════════╝ -->

<div align="center">

<!-- ░░ ANIMATED HEADER BANNER ░░ -->
<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&color=0:7F00FF,50:00C9FF,100:00FFA3&height=230&section=header&text=SHWETA%20AI&fontSize=78&fontColor=ffffff&animation=fadeIn&fontAlignY=36&desc=Your%20Voice-First%20AI%20Desktop%20Companion&descAlignY=58&descSize=20" />

<!-- ░░ TYPING INTRO ░░ -->
<a href="https://github.com/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant">
  <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=24&pause=1000&color=00C9FF&center=true&vCenter=true&width=820&lines=Namaste!+Main+Shweta+hoon+%F0%9F%91%8B;A+3D+VRM+avatar+that+actually+talks+back;Voice-controlled+%7C+100%2B+desktop+actions;Groq+%E2%86%92+Gemini+%E2%86%92+GitHub+Models+fallback+chain;Built+in+Hinglish%2C+for+India+%F0%9F%87%AE%F0%9F%87%B3" alt="Typing SVG" />
</a>

<br/>

<!-- ░░ TOP BADGES ░░ -->
<p>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux-0078D6?style=for-the-badge&logo=windows&logoColor=white" />
  <img src="https://img.shields.io/badge/UI-PyQt5%20%2B%20VRM%20Avatar-41CD52?style=for-the-badge&logo=qt&logoColor=white" />
  <img src="https://img.shields.io/badge/Voice-Hinglish%20%F0%9F%97%A3%EF%B8%8F-FF6B6B?style=for-the-badge" />
  <img src="https://img.shields.io/badge/License-All%20Rights%20Reserved-important?style=for-the-badge" />
</p>

<!-- ░░ REPO STAT BADGES ░░ -->
<p>
  <img src="https://img.shields.io/github/stars/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=social" />
  <img src="https://img.shields.io/github/forks/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=social" />
  <img src="https://img.shields.io/github/last-commit/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=flat-square&color=blueviolet" />
  <img src="https://img.shields.io/github/repo-size/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant?style=flat-square&color=blue" />
</p>

<!-- ░░ QUICK NAV ░░ -->
<p>
  <a href="#-what-is-shweta">About</a> &nbsp;•&nbsp;
  <a href="#-feature-arsenal">Features</a> &nbsp;•&nbsp;
  <a href="#%EF%B8%8F-architecture">Architecture</a> &nbsp;•&nbsp;
  <a href="#-tech-stack">Tech Stack</a> &nbsp;•&nbsp;
  <a href="#-quick-start">Quick Start</a> &nbsp;•&nbsp;
  <a href="#%EF%B8%8F-voice-commands">Commands</a> &nbsp;•&nbsp;
  <a href="#-troubleshooting">Troubleshooting</a>
</p>

</div>

<!-- ░░ ANIMATED DIVIDER ░░ -->
<img src="https://raw.githubusercontent.com/Trilokia/Trilokia/379277808c61ef204768a61bbc5d25bc7798ccf1/bottom_header.svg" width="100%"/>

## 🪄 What is Shweta?

> **Shweta** ek voice-first AI desktop assistant hai — ek warm, witty *Indian best-friend* jo aapke saath Hinglish mein baat karti hai, aapka computer chalati hai, aur ek live **3D VRM avatar** ke through emotions ke saath react karti hai.

She isn't another "type-a-prompt" chatbot. Bolo **"Hey Shweta"** ya press a hotkey, and she *listens, thinks, acts* — opening apps, driving your browser, reading your screen, sending WhatsApp messages, controlling Spotify, and running **100+ desktop actions** — all hands-free.

<div align="center">
<table>
<tr>
<td align="center">🎙️<br/><b>Voice-First</b><br/><sub>Wake word + hotkey</sub></td>
<td align="center">🧠<br/><b>Multi-Brain AI</b><br/><sub>3-provider failover</sub></td>
<td align="center">💃<br/><b>Live 3D Avatar</b><br/><sub>VRM + lip-sync</sub></td>
<td align="center">🇮🇳<br/><b>Hinglish Native</b><br/><sub>Built for India</sub></td>
<td align="center">🤖<br/><b>Autonomous Agent</b><br/><sub>Plans & executes</sub></td>
</tr>
</table>
</div>

<!-- ░░ SCREENSHOT PLACEHOLDER ░░ -->
<div align="center">
<br/>
<img src="https://img.shields.io/badge/📸_Demo_GIF_%2F_Screenshots-Add_yours_here-ff69b4?style=for-the-badge" />
<br/>
<sub><i>Tip: Drop a screen-recording GIF in <code>/assets</code> and embed it here — a 5-second demo = 10× more stars ⭐</i></sub>
</div>

<br/>

## 🚀 Feature Arsenal

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Voice & Speech
- **Wake word** — say *"Hey Shweta"* (custom-trained model)
- **Google STT** — Hindi + English recognition
- **Murf AI Falcon** premium Indian voice (Pooja)
- Fallbacks: **Amazon Polly** (generative) → **Sarvam** → **Edge-TTS** → **pyttsx3** (offline)
- SSML emotional delivery + Hinglish→Devanagari normalizer
- Singleton `AudioHub` — zero mic conflicts

### 🧠 Multi-Provider AI Brain
- **Groq** (primary, blazing fast) → **Gemini 2.5 Flash** → **freemodel.in** → **GitHub Models**
- Instant **429 failover** — never goes down
- Structured JSON routing: `{action, params, reply, emotion}`
- Persistent long-term memory (`user_memory.json`)

### 💃 Live 3D VRM Avatar
- Three.js + three-vrm in `QWebEngineView`
- Real-time **RMS lip-sync** @ 30 fps
- Idle animations: breathing, blinking, eye-tracking
- 9 emotions: happy, sad, angry, surprised, curious, sleepy…
- Multiple swappable avatar models

</td>
<td width="50%" valign="top">

### 🖥️ 100+ Desktop Actions
- Open/close **any app**, window snap & switch
- Volume, brightness, screenshots, lock, shutdown
- File ops: create / move / rename / search
- Live system diagnostics — RAM, CPU, battery, WiFi

### 🌐 Autonomous Browser Agents
- **Playwright** + **Selenium** web automation
- Multi-tab browser agent tasks
- **Gemini Vision** — `read_screen` understands what's on display
- TradingView + market/crypto/stocks lookup

### 🎛️ Skills & Integrations
- **Telegram bot** — remote control + safe file sharing
- **WhatsApp** messaging • **Gmail** • **Spotify Connect**
- **MediaPipe** hand-gesture control (webcam)
- Music identification (Shazam) • timers • notes • games
- Daily briefing, health reminders, personality modes

### 🛡️ Safety First
- Dangerous actions (`shutdown`, `empty_recycle_bin`) require confirmation
- RAM-aware throttling for heavy agents
- Telegram user-ID allow-listing

</td>
</tr>
</table>

<div align="center">
<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&size=18&pause=1200&color=00FFA3&center=true&vCenter=true&width=700&lines=%22YouTube+kholo%22+%E2%86%92+done.;%22Screenshot+lo%22+%E2%86%92+done.;%22Pune+ka+mausam+batao%22+%E2%86%92+done.;%22Shweta%2C+mera+screen+padho%22+%E2%86%92+done." />
</div>

<br/>

## 🏗️ Architecture

```mermaid
flowchart TD
    A([🎤 Wake Word / Hotkey]) --> B[AudioHub • Mic Capture]
    B --> C[Google STT<br/>Hindi + English]
    C --> D{🧠 Multi-Provider AI Brain}
    D -->|primary| G[Groq]
    D -->|fallback 1| GE[Gemini 2.5 Flash]
    D -->|fallback 2| FM[freemodel.in]
    D -->|fallback 3| GH[GitHub Models]
    G & GE & FM & GH --> E[Agent Coordinator<br/>JSON: action · params · reply · emotion]
    E --> F[DesktopController<br/>100+ actions]
    E --> V[🗣️ Voice Output<br/>Murf → Polly → Edge → pyttsx3]
    E --> AV[💃 VRM Avatar<br/>lip-sync + emotion]
    F --> S1[Apps / Files / System]
    F --> S2[Browser Agents<br/>Playwright · Selenium]
    F --> S3[Vision · Gesture · Market]
    F --> S4[Telegram · WhatsApp · Spotify]

    classDef brain fill:#7F00FF,stroke:#00C9FF,color:#fff;
    classDef action fill:#00C9FF,stroke:#fff,color:#000;
    class D,E brain;
    class F,S1,S2,S3,S4 action;
```

<details>
<summary><b>📂 Click to expand — Project Structure</b></summary>

```
shweta-ai-powered-desktop-assistant/
├── main.py                     # 🚪 Entry point — orchestrates everything
├── config.py                   # ⚙️  Settings, API keys, system prompt
├── .env.example                # 🔑 Environment template
├── requirements.txt            # 📦 Python dependencies
│
├── agent/                      # 🤖 Phase-2 autonomous agent system
│   ├── orchestrator.py         #     high-level coordinator
│   ├── planner.py              #     task decomposition
│   ├── loop.py / task_manager.py
│   ├── safety.py / audit.py    #     guardrails + audit trail
│   └── tools/                  #     desktop · file_ops · research · computer_use · code_exec
│
├── assistant/
│   ├── audio_hub.py            # 🎧 Singleton mic manager (no conflicts)
│   ├── voice_input.py          # 🎤 STT
│   ├── voice_output.py         # 🔊 TTS (Murf → Polly → Edge → pyttsx3)
│   ├── ai_brain.py             # 🧠 Multi-provider failover
│   ├── agent_system.py         #     multi-agent routing
│   ├── desktop_control.py      # 🕹️  Action router (100+ actions)
│   ├── hinglish_to_devanagari.py
│   ├── channels/telegram_bot.py
│   ├── ui/
│   │   ├── avatar_window.py    # 💃 VRM avatar window
│   │   └── avatar/             #     .vrm models + three-vrm viewer
│   └── skills/                 # 🧩 browser · vision · gesture · spotify · market …
│
├── train_wakeword.py           # 🗣️  "Hey Shweta" training
├── installer.iss / shweta.spec # 📦 Inno Setup + PyInstaller build
└── docs: DOCUMENTATION.md · VOICE_ENGINE_DOCUMENTATION.md · PROJECT_CONTEXT.md
```
</details>

<br/>

## 🛠️ Tech Stack

<div align="center">

<img src="https://skillicons.dev/icons?i=python,qt,tensorflow,pytorch,selenium,aws,gcp,git&theme=dark" />

<br/><br/>

| Layer | Technology |
|:--|:--|
| 🖼️ **UI** | PyQt5 · QWebEngineView · Three.js · three-vrm |
| 🎤 **Voice In** | sounddevice · Google Speech API · Vosk (offline) |
| 🔊 **Voice Out** | Murf AI Falcon · Amazon Polly · Sarvam · Edge-TTS · pyttsx3 |
| 🧠 **AI** | Groq · Gemini 2.5 Flash · freemodel.in · GitHub Models |
| 👁️ **Vision** | Gemini Vision · OpenCV · MediaPipe |
| 🌐 **Automation** | Playwright · Selenium · pyautogui · pywinauto |
| 🔌 **Integrations** | python-telegram-bot · spotipy · Google API · boto3 |
| 🧰 **Core** | numpy · torch · psutil · APScheduler · pydantic |

</div>

<br/>

## ⚡ Quick Start

### ✅ Prerequisites
- **Python 3.10+**
- A **microphone**
- At least **one free AI key** → [Gemini](https://aistudio.google.com/apikey) or [Groq](https://console.groq.com) (no credit card!)

### 📥 Installation

```bash
# 1️⃣ Clone
git clone https://github.com/Prathameshkhairnarr/shweta-ai-powered-desktop-assistant.git
cd shweta-ai-powered-desktop-assistant

# 2️⃣ Virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux / macOS

# 3️⃣ Dependencies
pip install -r requirements.txt

# 4️⃣ (Linux only) PortAudio for mic
sudo apt-get install portaudio19-dev python3-pyaudio

# 5️⃣ Playwright browsers (for browser agents)
playwright install
```

### 🔑 Configure keys

```bash
cp .env.example .env     # Linux
copy .env.example .env   # Windows
```

Minimum setup — bas ek free AI key daalo:

```env
GROQ_API_KEY=your-free-groq-key        # OR
GEMINI_API_KEY=AIzaSy-your-free-key
ASSISTANT_NAME=Shweta
DEFAULT_LANGUAGE=hi-IN
DEFAULT_CITY=Pune
```

> 🎙️ Premium voices (Murf / Polly / Sarvam), Telegram, Spotify, email — **all optional**. Shweta free voices ke saath out-of-the-box chalti hai.

### ▶️ Run

```bash
python main.py
```

On Windows you can also just double-click **`Start Shweta.bat`**. Then say **"Hey Shweta"** or press **`Ctrl+Shift+A`** — and start talking! 🎉

<br/>

## ⌨️ Voice Commands

<table>
<tr>
<th>🇮🇳 Hinglish</th><th>⚡ Action</th><th>🇬🇧 English</th>
</tr>
<tr><td><code>YouTube kholo</code></td><td>Opens YouTube</td><td><code>Open YouTube</code></td></tr>
<tr><td><code>Google pe search karo …</code></td><td>Web search</td><td><code>Search for …</code></td></tr>
<tr><td><code>Screenshot lo</code></td><td>Takes a screenshot</td><td><code>Take a screenshot</code></td></tr>
<tr><td><code>Mera screen padho</code></td><td>Gemini Vision reads screen</td><td><code>Read my screen</code></td></tr>
<tr><td><code>Pune ka mausam batao</code></td><td>Weather report</td><td><code>Weather in Mumbai</code></td></tr>
<tr><td><code>Volume badha do</code></td><td>Volume up</td><td><code>Turn up the volume</code></td></tr>
<tr><td><code>5 minute ka timer lagao</code></td><td>Sets a timer</td><td><code>Set a 5-minute timer</code></td></tr>
<tr><td><code>Gaana bajao …</code></td><td>Spotify / YouTube music</td><td><code>Play …</code></td></tr>
<tr><td><code>Screen lock karo</code></td><td>Locks the PC</td><td><code>Lock the screen</code></td></tr>
<tr><td><code>Band karo / Bye bye</code></td><td>Exits Shweta</td><td><code>Goodbye</code></td></tr>
</table>

**Hotkeys** → `Ctrl+Shift+A` listen · `Ctrl+Shift+Q` quit · **"Hey Shweta"** wake word anytime.

<br/>

## 🧩 Extending Shweta — Add a Skill

```python
# 1. assistant/skills/myskill.py
def do_something(arg: str) -> dict:
    return {"status": "success", "message": f"Done: {arg}"}
```
```python
# 2. Register in assistant/desktop_control.py
self._action_map["do_something"] = lambda p: do_something(p.get("arg", ""))
```
```text
# 3. Add the action to the system prompt in config.py — Shweta instantly knows it 🎯
```

<br/>

## 🧯 Troubleshooting

<details>
<summary><b>🎤 Microphone not detected</b></summary>

Ensure the mic is set as default. On Linux install `portaudio19-dev`. The `AudioHub` singleton prevents wake-word ↔ STT conflicts — restart if mic was grabbed by another app.
</details>

<details>
<summary><b>🔊 Voice sounds robotic / silent</b></summary>

Shweta cascades Murf → Polly → Sarvam → Edge-TTS → pyttsx3. If premium keys are empty it uses free Edge-TTS automatically. Set <code>LOG_LEVEL=DEBUG</code> to see which engine is active.
</details>

<details>
<summary><b>🧠 AI errors / rate limits</b></summary>

A 429 on one provider auto-fails over to the next. Add a second free key (Groq + Gemini) for best uptime.
</details>

<details>
<summary><b>🪟 PyAudio fails on Windows</b></summary>

Install Microsoft Visual C++ Build Tools, or grab a prebuilt PyAudio wheel and <code>pip install &lt;file&gt;.whl</code>.
</details>

<br/>

## 🗺️ Roadmap

- [x] Multi-provider AI failover
- [x] Live VRM avatar with lip-sync & emotions
- [x] 100+ desktop actions + browser agents
- [x] Telegram remote control
- [ ] Fully autonomous "do-everything-by-voice" system agent
- [ ] Desktop Mate-style transparent overlay mode
- [ ] One-click installer polish

<br/>

<div align="center">

## 🤝 Contributing

Pull requests welcome! Fork → branch → PR. For big changes, open an issue first.

## ⭐ Star History

<a href="https://star-history.com/#Prathameshkhairnarr/shweta-ai-powered-desktop-assistant&Date">
  <img src="https://api.star-history.com/svg?repos=Prathameshkhairnarr/shweta-ai-powered-desktop-assistant&type=Date" width="600" />
</a>

<br/><br/>

## 👨‍💻 Author

**Prathamesh Khairnar** · Mobile & AI Product Builder
<p>
  <a href="https://github.com/Prathameshkhairnarr"><img src="https://img.shields.io/badge/GitHub-Prathameshkhairnarr-181717?style=for-the-badge&logo=github" /></a>
</p>

<i>Built with ❤️, chai ☕, and a lot of "Hey Shweta…" in India 🇮🇳</i>

</div>

<!-- ░░ ANIMATED FOOTER ░░ -->
<img width="100%" src="https://capsule-render.vercel.app/api?type=waving&color=0:00FFA3,50:00C9FF,100:7F00FF&height=140&section=footer" />


---

## License

Copyright © 2026 Prathamesh Ravindra Khairnar. All rights reserved.

This project is publicly visible for viewing and evaluation only. No permission is granted to copy, modify, distribute, or use it commercially without prior written permission. See [LICENSE](LICENSE) for details.
