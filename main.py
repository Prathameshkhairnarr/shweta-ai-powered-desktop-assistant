"""
Shweta AI Desktop Assistant — Main Entry Point.
A voice-controlled AI desktop assistant with animated 3D avatar UI.

UI: PyQt5 AvatarWindow (3D VRM avatar with lip sync)
Old Tkinter UI is commented out below for easy rollback.
"""

import logging
import queue
import sys
import threading
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from config import ASSISTANT_NAME, LOG_LEVEL
from assistant.voice_input import VoiceInput
from assistant.voice_output import VoiceOutput
from assistant.agent_system import MultiAgentBrain
from assistant.desktop_control import DesktopController
from agent.orchestrator import AgentOrchestrator
from agent.types import AgentEvent, EventType
from assistant.channels.telegram_bot import ShwetaTelegramBot
from assistant.activation import setup_activation
from assistant.skills.proactive_agent import ProactiveManager

# --- OLD TKINTER UI (commented out — kept for easy rollback) ---
# from assistant.ui import AssistantUI
# To revert: uncomment above, comment out AvatarWindow import below,
# and replace all AvatarWindow usage with AssistantUI in ShwetaAssistant.

# --- NEW PyQt5 Avatar UI ---
sys.path.insert(0, str(Path(__file__).parent / "assistant" / "ui"))
from avatar_window import AvatarWindow

# Configure logging
# Configure beautiful terminal logging (colors, spacing, feature names)
from assistant.terminal_ui import setup_terminal_logging, print_banner, print_status
setup_terminal_logging(LOG_LEVEL)
logger = logging.getLogger(__name__)


def _source_name(src: str) -> str:
    """Map a Windows media SourceAppUserModelId to a friendly app name for the dock."""
    s = (src or "").lower()
    table = [
        ("spotify", "Spotify"), ("youtube", "YouTube"), ("chrome", "Chrome"),
        ("msedge", "Edge"), ("edge", "Edge"), ("firefox", "Firefox"),
        ("brave", "Brave"), ("opera", "Opera"), ("vlc", "VLC"),
        ("zunemusic", "Groove"), ("groove", "Groove"),
        ("zunevideo", "Movies & TV"), ("video.ui", "Movies & TV"),
        ("wmplayer", "Media Player"), ("itunes", "iTunes"),
        ("amazonmusic", "Amazon Music"), ("gaana", "Gaana"), ("jiosaavn", "JioSaavn"),
    ]
    for key, name in table:
        if key in s:
            return name
    # fallback: strip the raw id down to something readable
    raw = (src or "").split("!")[0]
    raw = raw.split("\\")[-1].replace(".exe", "").replace("_", " ").strip()
    return (raw[:14].title() if raw else "Playing")


class ShwetaAssistant:
    """Main application class that orchestrates all components."""

    def __init__(self) -> None:
        """Initialize all assistant components."""
        # Print beautiful startup banner
        print_banner()
        logger.info(f"Starting {ASSISTANT_NAME} AI Desktop Assistant...")

        # Command queue for thread-safe communication
        self.command_queue: queue.Queue = queue.Queue()
        self._shutting_down = False

        # Initialize components with status display
        print()
        self.voice_input = VoiceInput()
        print_status("Voice Input", "OK" if self.voice_input.is_available else "FAIL",
                     "Microphone detected" if self.voice_input.is_available else "No mic found")

        self.voice_output = VoiceOutput()
        _vo = self.voice_output
        if _vo._murf_available:
            _vo_status, _vo_detail = "OK", "Murf Falcon 2.1 (Pooja, Conversational) + Polly fallback"
        elif _vo._polly_available:
            _vo_status, _vo_detail = "OK", "Amazon Polly (fallback only)"
        else:
            _vo_status, _vo_detail = "FAIL", "pyttsx3 offline only"
        print_status("Voice Output", _vo_status, _vo_detail)

        self.ai_brain = MultiAgentBrain()
        print_status("AI Brain", "OK", self.ai_brain.status_label)

        self.desktop_control = DesktopController(
            on_timer_complete=self._on_timer_complete
        )
        print_status("Desktop Control", "OK", "System + Apps + Files")

        # Agent Orchestrator — autonomous multi-step agent (Phase 2)
        self.orchestrator = AgentOrchestrator(
            multi_agent_brain=self.ai_brain,
            desktop_controller=self.desktop_control,
            event_callback=self._on_agent_event,
        )
        print_status("Agent Orchestrator", "OK", "ReAct loop + tool registry active")

        # Pending confirmation for agent HIGH-risk actions
        self._pending_agent_confirm: str | None = None  # task_id waiting for confirm
        print()

        # Initialize PyQt5 Avatar UI (main thread)
        self.ui = AvatarWindow(
            on_mic_click=self._on_mic_click,
            on_quick_action=self._on_quick_action,
            on_close=self._begin_shutdown,
            on_text_submit=self._on_text_submit,
        )

        # Connect lip sync: voice_output → avatar
        self.voice_output.set_lip_sync_callback(self._on_lip_sync)

        # Connect window shake reactions to voice output (with emotion for voice style)
        self.ui.set_speak_reaction_fn(
            lambda text, emotion=None: self.voice_output.speak_reaction(text, emotion=emotion)
        )

        # Connect music vibe to avatar
        self.desktop_control.set_music_vibe_callback(self._on_music_vibe)

        # Connect change style callback
        self.desktop_control.set_change_style_callback(self._on_change_style)

        # Set mic button state based on microphone availability
        if not self.voice_input.is_available:
            self.ui.set_mic_enabled(False)
            self.ui.set_text("⚠ Microphone not found")

        # State tracking
        self._is_listening = False
        self._is_processing = False
        self._pending_confirm = None
        self._is_music_active = False
        import time
        self._last_activity_time = time.time()

        # Register global hotkeys
        self._register_hotkeys()

        # Wake word — separate process, no mic conflict
        self._start_wake_word()

        # Start Telegram bot (background)
        self._start_telegram_bot()

        # Connect health reminders to voice
        self.desktop_control.health.speak = lambda text: self.voice_output.speak(text)

        # Connect language manager to voice output
        self.desktop_control.language  # initialized

        # Start idle check timer (checks every 10 seconds)
        self._init_idle_timer()

        # Initialize Daily Briefing Manager
        from assistant.skills.daily_briefing import DailyBriefingManager
        self.briefing_manager = DailyBriefingManager()

        # Initialize Proactive Notifications Manager
        self.proactive_manager = ProactiveManager(
            ai_brain=self.ai_brain,
            desktop_control=self.desktop_control,
            on_notify_callback=self._on_proactive_notify
        )
        self.proactive_manager.start()

        # Greet user on startup — deliver briefing if first time today, else simple greet
        # Wait for avatar to fully load (VRM takes ~3 sec)
        QTimer_singleshot_greet = threading.Timer(2.5, self._startup_greet_or_briefing)
        QTimer_singleshot_greet.daemon = True
        QTimer_singleshot_greet.start()

    def _startup_greet_or_briefing(self) -> None:
        """On startup: deliver daily briefing if not yet done today, else simple greet."""
        from assistant.skills.daily_briefing import should_brief_today, is_briefing_time

        # Set callbacks for briefing manager
        self.briefing_manager.set_callbacks(
            speak_fn=lambda text: self.voice_output.speak(
                text,
                callback=lambda: self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
            ),
            set_emotion_fn=lambda e, i: self.ui.schedule(self.ui.set_emotion, e, i),
            show_bubble_fn=lambda t, d: self.ui.schedule(self.ui.show_chat_bubble, t, d),
        )

        if should_brief_today() and is_briefing_time():
            # Deliver full briefing
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
            self.ui.schedule(self.ui.set_emotion, "happy", 0.8)
            self.briefing_manager.deliver()
        else:
            # Simple greeting — happy face + cheerful voice to match the hand wave.
            self._is_processing = True  # Prevent interruption during greeting
            greeting = f"नमस्ते! मैं {ASSISTANT_NAME} हूँ, आपकी मदद के लिए तैयार।"
            self.ui.schedule(self.ui.set_text, greeting)
            self.ui.schedule(self.ui.set_emotion, "happy", 0.9)
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
            self.voice_output.speak(
                greeting,
                emotion="happy",
                callback=self._on_speaking_done
            )

    def _on_proactive_notify(self, message: str) -> None:
        """Callback when the ProactiveManager wants to notify the user."""
        # Only notify if we are idle
        if self._is_processing or self._is_listening or self.voice_output.is_speaking or self._is_music_active:
            logger.info("Skipped proactive notification because assistant is busy.")
            return

        self._is_processing = True
        self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
        self.ui.schedule(self.ui.set_emotion, "neutral", 0.6)
        self.ui.schedule(self.ui.set_text, f"🔔 {message}")
        self.ui.schedule(self.ui.show_chat_bubble, message, 6.0)
        
        current_voice = self.desktop_control.language.get_voice()
        self.voice_output.speak(message, voice=current_voice, callback=self._on_speaking_done)

    def _on_lip_sync(self, volume: float) -> None:
        """Callback from voice_output with audio volume for lip sync."""
        self.ui.schedule(self.ui.set_lip_sync, volume)

    def _on_music_vibe(self, mood: str, bpm: int) -> None:
        """Callback when music starts/stops — trigger avatar vibe animation."""
        if mood == "stop":
            js_code = "if(window.stopMusicVibe) window.stopMusicVibe()"
            self._is_music_active = False
        else:
            js_code = f"if(window.startMusicVibe) window.startMusicVibe('{mood}', {bpm})"
            self._is_music_active = True
        self.ui.schedule(lambda: self.ui._run_js(js_code))
        logger.info(f"[Music Vibe] {mood} @ {bpm} BPM")

    def _start_lyrics(self, query: str) -> None:
        """Fetch synced lyrics for the playing song and scroll them on the dock
        karaoke-style. No-op in avatar mode (set_lyric is guarded). Sync is
        approximate — YouTube load/ad time offsets the real start."""
        import time
        token = time.time()
        self._lyrics_token = token

        def _emit(cur_line, next_line, title=None, artist=None):
            self.ui.schedule(self.ui.set_now_playing, (title or query[:40] or "Music"),
                             (artist or "Spotify"), "#1DB954", "#1ed760")
            self.ui.schedule(self.ui.set_lyric, "", cur_line, next_line)

        def _synced_run():
            """Real sync via the Windows media session: true position, pause-aware."""
            from assistant.skills import media_session as ms
            from assistant.skills.lyrics import fetch_synced_lyrics
            # Wait for the song to actually begin (Spotify launch + search + play).
            deadline = time.time() + 25
            np = None
            while time.time() < deadline and self._lyrics_token == token and not self._shutting_down:
                np = ms.get_now_playing("spotify")
                if np and np.get("title"):
                    break
                time.sleep(0.6)
            if not np or not np.get("title"):
                return False  # nothing playing yet → let caller fall back
            cur_title, lines, last_cur = None, None, -2
            while self._lyrics_token == token and not self._shutting_down:
                np = ms.get_now_playing("spotify")
                if not np or not np.get("title"):
                    break  # playback ended / Spotify closed → stop lyrics
                if np["title"] != cur_title:
                    cur_title = np["title"]
                    key = (np["title"] + " " + np["artist"]).strip()
                    lines, _ = fetch_synced_lyrics(key)
                    if not lines:
                        lines, _ = fetch_synced_lyrics(query)
                    last_cur = -2
                    logger.info("[Lyrics] track='%s' synced=%s", key, bool(lines))
                    if not lines:
                        _emit("♪ " + np["title"], np["artist"], np["title"], np["artist"])
                if not np.get("playing"):
                    time.sleep(0.4)  # PAUSED → hold the current line, don't advance
                    continue
                if lines:
                    pos = np.get("position", 0.0)
                    cur = -1
                    for i, (tt, _t) in enumerate(lines):
                        if tt <= pos:
                            cur = i
                        else:
                            break
                    if cur != last_cur:
                        last_cur = cur
                        if cur < 0:
                            _emit("♪", lines[0][1], np["title"], np["artist"])
                        else:
                            nxt = lines[cur + 1][1] if cur + 1 < len(lines) else ""
                            _emit(lines[cur][1], nxt, np["title"], np["artist"])
                time.sleep(0.3)
            return True

        def _approx_run():
            """Fallback (no winsdk): approximate timer-based scroll by query."""
            from assistant.skills.lyrics import fetch_synced_lyrics
            lines, _ = fetch_synced_lyrics(query)
            if not lines or self._lyrics_token != token or self._shutting_down:
                return
            time.sleep(3.0)
            start = time.time()
            while self._lyrics_token == token and not self._shutting_down:
                elapsed = time.time() - start
                cur = -1
                for i, (tt, _t) in enumerate(lines):
                    if tt <= elapsed:
                        cur = i
                    else:
                        break
                if cur < 0:
                    _emit("♪", lines[0][1])
                else:
                    nxt = lines[cur + 1][1] if cur + 1 < len(lines) else ""
                    _emit(lines[cur][1], nxt)
                if elapsed > lines[-1][0] + 6:
                    break
                time.sleep(0.5)

        def _run():
            try:
                from assistant.skills import media_session as ms
                if ms.available():
                    if _synced_run():
                        return
                _approx_run()
            except Exception as e:
                logger.warning(f"[Lyrics] {e}")

        threading.Thread(target=_run, daemon=True, name="LyricsScroll").start()

    def _on_change_style(self, style_type: str) -> None:
        """Callback to change avatar style."""
        self.ui.schedule(lambda: self.ui.change_style(style_type))

    def _on_quick_action(self, action_str: str) -> None:
        """Handle quick action button clicks from avatar UI."""
        if self._shutting_down:
            return
        import time
        self._last_activity_time = time.time()
        if self._is_processing:
            return

        def _execute():
            self._is_processing = True
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_THINKING)
            try:
                # Parse action string (format: "action_name" or "action_name:param")
                parts = action_str.split(":", 1)
                action = parts[0]
                params = {}
                if len(parts) > 1:
                    params = {"mood": parts[1]} if action == "spotify_mood" else {"city": parts[1]}

                result = self.desktop_control.execute(action, params)
                reply = result.get("message", "Done!")

                self.ui.schedule(self.ui.set_text, f"💬 {reply}")
                self.ui.schedule(self.ui.show_chat_bubble, reply, 5.0)
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
                current_voice = self.desktop_control.language.get_voice()
                self.voice_output.speak(reply, voice=current_voice, callback=self._on_speaking_done)
            except Exception as e:
                logger.error(f"Quick action failed: {e}")
                self._is_processing = False
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)

        thread = threading.Thread(target=_execute, daemon=True)
        thread.start()

    def _on_text_submit(self, text: str) -> None:
        """Typed command from the dock (⌨) or a Haan/Nahi button — process it
        exactly like a spoken utterance."""
        if self._shutting_down or not text:
            return
        if getattr(self, "_is_processing", False):
            return
        threading.Thread(target=self._process_input, args=(text,), daemon=True).start()

    def _on_mic_click(self) -> None:
        """Handle mic click — if stuck in thinking/speaking, reset. Otherwise start listening."""
        if self._shutting_down:
            return
        import time
        self._last_activity_time = time.time()

        if getattr(self, '_is_idle_talking', False):
            # Interrupted idle speech! Stop speaking immediately and proceed to listen
            self.voice_output.stop()
            self._is_idle_talking = False
            self._is_processing = False
            logger.info("Idle talking interrupted. Listening...")
        elif self._is_processing or self._is_listening:
            # RESET — force stop everything and go back to idle
            self._is_processing = False
            self._is_listening = False
            self.voice_output.stop()
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
            self.ui.schedule(self.ui.set_text, "Reset! Click again to speak.")
            logger.info("User reset — back to idle.")
            return

        # Start listening in a background thread
        thread = threading.Thread(target=self._listen_and_process, daemon=True)
        thread.start()

    def _listen_and_process(self) -> None:
        """Listen for voice input and process it (runs in background thread)."""
        try:
            if self._shutting_down:
                return
            self._is_listening = True
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_LISTENING)

            # Listen with VAD callbacks
            def on_listening():
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_LISTENING)

            def on_processing():
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_THINKING)

            text = self.voice_input.listen(on_listening=on_listening, on_processing=on_processing)

            self._is_listening = False

            if self._shutting_down:
                return

            if not text:
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
                self.ui.schedule(self.ui.set_text, "समझ नहीं आया, फिर से बोलो...")
                self.voice_output.speak(
                    "समझ नहीं आया, फिर से बोलो।",
                    callback=lambda: self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
                )
                return

            # Show recognized text
            self.ui.schedule(self.ui.set_text, f"🗣 {text}")

            # Process with AI
            self._process_input(text)

        except Exception as e:
            if self._shutting_down:
                return
            logger.error(f"Listen/process error: {e}", exc_info=True)
            self._is_listening = False
            self._is_processing = False
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
            self.ui.schedule(self.ui.set_text, "Kuch gadbad hui, phir try karo.")

    # ==================================================================
    # Phase B — interactive slot-filling for order_food / book_flight
    # Shweta asks for the missing bits (provider, item, route), remembers
    # the answers across turns, then runs the action.
    # ==================================================================
    def _detect_provider(self, text: str):
        """Detect a food provider from speech (roman or Devanagari)."""
        t = (text or "").lower()
        if "zomato" in t or "zomato" in t or "ज़ोमैटो" in text or "जोमैटो" in text or "जोमाटो" in text:
            return "Zomato"
        if "swiggy" in t or "swigy" in t or "स्विगी" in text or "स्विग्गी" in text:
            return "Swiggy"
        return None

    def _ask_user(self, question: str) -> None:
        """Speak a follow-up question to the user and show it on the avatar."""
        try:
            self.ui.schedule(self.ui.set_emotion, "curious", 0.7)
            self.ui.schedule(self.ui.show_chat_bubble, question, 6.0)
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
        except Exception:
            pass
        try:
            voice = self.desktop_control.language.get_voice()
            self.voice_output.speak(question, voice=voice)
        except Exception:
            try:
                self.voice_output.speak(question)
            except Exception:
                pass

    def _slot_question(self, action: str, slot: str) -> str:
        if action == "order_food":
            if slot == "provider":
                return "Kaunse platform se — Swiggy ya Zomato?"
            if slot == "item":
                return "Kya order karna hai?"
        if action == "book_flight":
            if slot == "route":
                return "Kahaan se kahaan ki flight? Jaise Nashik se Mumbai."
        return "Thoda aur detail batao."

    def _maybe_start_slot_fill(self, action: str, params: dict, text: str) -> bool:
        """If required info is missing, ask the user and enter pending mode.
        Returns True when a question was asked (caller should NOT execute yet)."""
        import re
        if action == "order_food":
            q = str(params.get("query", "")).strip()
            prov = self._detect_provider(q) or self._detect_provider(text)
            core = q
            for w in ("swiggy", "zomato"):
                core = re.sub(w, "", core, flags=re.I)
            core = core.strip(" .,-|")
            item = q.strip() if len(core) >= 3 else None
            slots = {"provider": prov, "item": item}
            need = ["provider", "item"]
            missing = [s for s in need if not slots.get(s)]
            if not missing:
                return False
            self._pending_slot = {"action": action, "slots": slots, "need": need}
            self._ask_user(self._slot_question(action, missing[0]))
            return True
        if action == "book_flight":
            q = str(params.get("query", "")).strip()
            has_route = bool(re.search(r'(\bse\b|\bto\b|से|\bfrom\b)', q, flags=re.I)) and len(q.split()) >= 3
            if has_route:
                return False
            self._pending_slot = {"action": action, "slots": {"route": None}, "need": ["route"]}
            self._ask_user(self._slot_question(action, "route"))
            return True
        return False

    def _handle_pending_slot(self, text: str) -> bool:
        """If we're mid-conversation filling slots, treat this utterance as the
        answer. Returns True if it was consumed (don't route to the brain)."""
        ps = getattr(self, "_pending_slot", None)
        if not ps:
            return False
        t = (text or "").strip()
        tl = t.lower()
        # explicit cancel
        if any(w in tl for w in ("cancel", "rehne do", "rhne do", "chhodo", "chodo", "kainsil")) \
                or "रहने दो" in t or "छोड़ो" in t or "कैंसल" in t:
            self._pending_slot = None
            self._ask_user("Theek hai, rehne deti hoon.")
            return True

        slots = ps["slots"]
        need = ps["need"]
        action = ps["action"]
        cur = next((s for s in need if not slots.get(s)), None)
        if cur == "provider":
            slots["provider"] = self._detect_provider(t) or ("Zomato" if "zomato" in tl else "Swiggy")
        elif cur == "item":
            slots["item"] = t
        elif cur == "route":
            slots["route"] = t

        nxt = next((s for s in need if not slots.get(s)), None)
        if nxt:
            self._ask_user(self._slot_question(action, nxt))
            return True

        # All slots filled → build params and run the action.
        self._pending_slot = None
        if action == "order_food":
            prov = slots.get("provider", "")
            item = slots.get("item", "")
            params = {"query": f"{prov} {item}".strip()}
            self._ask_user(f"{prov} pe {item} dhoondh rahi hoon, cart tak le jaake browser khula chhod dungi. Payment aap karna.")
        elif action == "book_flight":
            params = {"query": slots.get("route", "")}
            self._ask_user(f"{slots.get('route','')} ki flights dekh rahi hoon. Booking aap karna.")
        else:
            params = {}
        try:
            result = self.desktop_control.execute(action, params)
            logger.info(f"[SlotFill] {action} executed → {result}")
        except Exception as e:
            logger.warning(f"[SlotFill] {action} execute failed: {e}")
        return True

    def _process_input(self, text: str) -> None:
        """
        Process user input through AI brain and execute actions.

        Args:
            text: Recognized speech text.
        """
        if self._shutting_down:
            return
        import time
        self._last_activity_time = time.time()
        self._is_processing = True
        self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_THINKING)
        self.ui.schedule(self.ui.show_typing_bubble)

        # Phase B: if we're waiting for the user to fill in provider/item/route,
        # THIS utterance is their answer — handle it, don't route to the brain.
        if self._handle_pending_slot(text):
            self._is_processing = False
            return

        # Check for special commands
        literal_route = self.ai_brain._fast_path(text, "desktop")
        literal_action = literal_route.get("action") if literal_route else None
        is_literal_command = literal_action in (
            "type_text", "copy_to_clipboard", "add_note", "set_reminder", "open_google")
        if not is_literal_command and self._handle_special_commands(text):
            self._is_processing = False
            return

        # Feed user context to AI (learning)
        try:
            self.ai_brain._user_context = self.desktop_control.learner.get_ai_context()
        except Exception:
            pass

        # NOTE: the pre-reply acknowledgement filler ("haan"/"hmm") was removed —
        # it made Shweta say an extra "haan/ahh" before EVERY reply, which felt
        # robotic (filler → pause → real reply = double utterance). With streaming
        # TTS the real reply already starts fast, so no filler is needed.

        # Send to Orchestrator (AgentOrchestrator → old brain fast-path or ReAct loop)
        route_started = time.monotonic()
        response = self.orchestrator.process(text, language_manager=self.desktop_control.language)
        logger.info("[Latency] routing=%.3fs action=%s",
                    time.monotonic() - route_started, response.get("action", "none"))

        # Track user patterns
        try:
            self.desktop_control.learner.track_topic(text)
        except Exception:
            pass

        action = response.get("action", "none")
        params = response.get("params", {})
        reply = response.get("reply", "")
        emotion = response.get("emotion", "neutral")
        agent = response.get("agent", "unknown")

        logger.info(f"[Response] agent={agent} action={action} emotion={emotion} reply='{reply[:120]}'")
        if params and action not in ("none", "agent_task"):
            logger.info(f"[Response] params={params}")

        # Detect user language from input for language-aware actions
        import re as _re
        _has_devanagari = len(_re.findall(r'[ऀ-ॿ]', text)) >= 2
        _hindi_words = {"kya", "kaise", "batao", "sunao", "bata", "khabar", "haal", "aaj", "kal", "abhi", "hain", "mujhe", "sunao", "dikha", "bolo"}
        _input_words = set(_re.findall(r'[a-zA-Z]+', text.lower()))
        _user_lang = "hi" if _has_devanagari or bool(_input_words & _hindi_words) else "en"

        # SAFETY: Ensure params is dict, action is string
        if not isinstance(params, dict):
            params = {}
        if not isinstance(action, str):
            action = "none"
        if not isinstance(reply, str):
            reply = str(reply) if reply else ""
        if not isinstance(emotion, str):
            emotion = "neutral"

        # Phase B: order_food / book_flight need provider + item (or route). If the
        # brain didn't supply them, ask the user instead of running a half-baked search.
        if action in ("order_food", "book_flight") and self._maybe_start_slot_fill(action, params, text):
            self._is_processing = False
            return

        # FALLBACK: If AI promised to play music in reply but didn't send action.
        # STT returns Devanagari so the song name isn't in the input — but the
        # brain's Roman reply ("Lubho ka gaana play kar rahi hoon") has it, so we
        # pull the actual song from the reply instead of a generic query.
        if (action == "none" or not action) and reply:
            reply_lower = reply.lower()
            # Only fire on an actual play-PROMISE ("play kar rahi hoon"), never on a
            # bare mention of "gaana"/"song" — otherwise a clarifying QUESTION like
            # "Kya aap koi gaana sunna chahte hain?" wrongly starts trending songs.
            music_promises = ["play kar rahi", "play kar rhi", "play kar di", "play kar diya",
                              "play rahi hoon", "laga rahi", "laga rhi", "laga diya", "laga di",
                              "chala rahi", "chala rhi", "chala diya", "baja rahi", "bajaa rahi",
                              "bajati hoon", "bajati hu", "suna rahi", "sunati hoon", "sunati hu"]
            _is_question = ("?" in reply_lower or any(q in reply_lower for q in (
                "kya aap", "chahte hain", "chahte ho", "chahoge", "sunna chah", "sunoge",
                "kaunsa", "konsa", "kaun sa", "which song", "batao kaun", "kaun sa gaana")))
            if (not _is_question) and any(word in reply_lower for word in music_promises):
                import re as _rem
                # Extract the real song name from the reply. In Hinglish the song
                # usually comes BEFORE the verb ("<song> ka gaana play kar rahi"),
                # so match on the leading phrase, not after the verb.
                _song = None
                _stop = {"main", "yeh", "ye", "ek", "koi", "aap", "mera", "meri", "abhi",
                         "wala", "trending", "spotify", "youtube", "gaana", "gana", "gaane",
                         "song", "pe", "par", "ka", "ki", "ke"}
                for _p in (
                    r'([a-z0-9][a-z0-9 ]{1,30}?)\s+(?:ka|ki|ke)\s+(?:gaana|gana|gaane|song)',
                    r'([a-z0-9][a-z0-9 ]{1,30}?)\s+(?:gaana|gana|gaane|song)\s+(?:play|chala|laga|baja|suna)',
                    r'([a-z0-9][a-z0-9 ]{1,30}?)\s+(?:play|chala|laga|baja|suna)\w*\s+(?:kar|rahi|rhi|do|rahe|raha)',
                ):
                    _m = _rem.search(_p, reply_lower)
                    if _m:
                        _cand = " ".join(w for w in _m.group(1).strip().split() if w not in _stop).strip()
                        if len(_cand) >= 2:
                            _song = _cand
                            break
                action = "spotify_play_song"
                if _song:
                    params = {"query": _song}
                elif any(m in reply_lower for m in ["calm", "relax", "shant", "chill", "lofi"]):
                    params = {"query": "chill lofi music"}
                elif any(m in reply_lower for m in ["happy", "khush", "upbeat"]):
                    params = {"query": "happy upbeat songs"}
                elif any(m in reply_lower for m in ["sad", "dukh", "udaas"]):
                    params = {"query": "sad songs"}
                elif any(m in reply_lower for m in ["coding", "focus", "concentrate"]):
                    params = {"query": "coding focus music"}
                elif any(m in reply_lower for m in ["workout", "gym", "exercise"]):
                    params = {"query": "workout songs"}
                else:
                    params = {"query": "trending songs"}
                logger.info(f"[FALLBACK] AI promised music — Spotify: {params['query']}")

        # FALLBACK: user asked to CLOSE an app but the brain emitted no action
        # while its reply claims it closed something ("Steam band kar diya").
        # If we recently opened an app, actually close it. Music has its own
        # pause handling above, so skip when music is active.
        if (action == "none" or not action) and reply and not getattr(self, "_is_music_active", False):
            _rl = reply.lower()
            _tl = text.lower()
            _close_cues = ("band kar", "bandh kar", "close kar", "band kardo", "band kr",
                           "band ho", "quit kar", "बंद कर", "बंद कर दो", "close")
            _last_app = getattr(self, "_last_opened_app", None)
            if _last_app and (any(w in _rl for w in _close_cues) or any(w in _tl for w in _close_cues)):
                action = "close_app"
                params = {"app_name": _last_app}
                logger.info(f"[FALLBACK] Close intent — closing last opened app: {_last_app}")

        # FALLBACK: user asked to OPEN an app but the brain emitted no action while
        # its reply claims it opened one ("VS Code khol diya"). Actually open it.
        if (action == "none" or not action) and reply:
            _rl = reply.lower()
            _tl = text.lower()
            _open_reply_cues = ("khol diya", "khol rahi", "khol di", "kholi", "open kar",
                                "launch kar", "chalu kar", "start kar")
            _open_text_cues = ("kholo", "khol do", "khol de", "open karo", "open kar do",
                               "launch", "chalu karo", "start karo", "khol")
            if any(c in _rl for c in _open_reply_cues) or any(c in _tl for c in _open_text_cues):
                # STT often returns Devanagari (Whisper), so the INPUT text won't
                # contain English app names — but the brain's REPLY is Roman
                # Hinglish ("Main calculator khol rahi hoon"), so match app names
                # against the reply too. Value = (action, params).
                _app_actions = {
                    "notepad": ("open_notepad", {}),
                    "calculator": ("open_calculator", {}), "calc": ("open_calculator", {}),
                    "command prompt": ("open_terminal", {}), "terminal": ("open_terminal", {}),
                    "cmd": ("open_terminal", {}),
                    "vs code": ("open_vscode", {}), "vscode": ("open_vscode", {}),
                    "spotify": ("open_spotify", {}), "youtube": ("open_youtube", {}),
                    "file manager": ("open_file_manager", {}), "file explorer": ("open_file_manager", {}),
                    "explorer": ("open_file_manager", {}),
                    "chrome": ("open_app", {"app_name": "chrome"}),
                    "brave": ("open_app", {"app_name": "brave"}),
                    "edge": ("open_app", {"app_name": "msedge"}),
                    "firefox": ("open_app", {"app_name": "firefox"}),
                }
                _combined = _rl + " || " + _tl  # reply (Roman) + input (maybe Devanagari)
                _open_action, _open_params = None, {}
                for _name, (_act, _prm) in _app_actions.items():
                    if _name in _combined:
                        _open_action, _open_params = _act, dict(_prm)
                        break
                if not _open_action:
                    # Generic: pull the app name from the REPLY (reliably Roman).
                    import re as _reo
                    _m = (_reo.search(r'([a-z0-9][a-z0-9 ]{1,19}?)\s*(?:kholo|khol do|khol de|khol|open|launch|chalu|start)', _rl)
                          or _reo.search(r'(?:open|launch|khol\w*)\s+([a-z0-9][a-z0-9 ]{1,19})', _rl))
                    if _m:
                        _stop = {"please", "zara", "ek", "mera", "meri", "the", "app", "ko", "main",
                                 "aap", "ka", "ki", "ke", "browser", "rahi", "rhi", "hoon", "hun", "hu",
                                 "kholo", "khol", "open", "launch", "do", "de", "karo", "kar", "diya", "di",
                                 "mode", "serious", "interactive", "avatar", "daily", "briefing"}
                        _appn = " ".join(w for w in _m.group(1).strip(" .,-").split() if w not in _stop).strip()
                        if len(_appn) >= 2 and _appn != "mode":
                            _open_action, _open_params = "open_app", {"app_name": _appn}
                if _open_action:
                    action, params = _open_action, _open_params
                    logger.info(f"[FALLBACK] Open intent — {action} {params}")

        # Set avatar emotion based on AI response
        if emotion:
            self.ui.schedule(self.ui.set_emotion, emotion, 0.8 if emotion != "neutral" else 0.0)
            # Match the VOICE style to the emotion too (happy sounds cheerful, etc.)
            try:
                self.voice_output.set_emotion_hint(emotion)
            except Exception:
                pass
            # Track mood for learning
            try:
                self.desktop_control.learner.track_mood(emotion)
            except Exception:
                pass

        # Stop music vibe if the current command is not related to music
        music_actions = {"play_youtube", "spotify_play_song", "spotify_play_playlist", "spotify_mood", "spotify_next", "spotify_previous", "spotify_play_pause", "media_play_pause", "media_next", "media_previous"}
        if not action or action == "none" or action not in music_actions:
            self.desktop_control._stop_music_vibe()

        # Inject detected language into language-aware actions
        if action in ("get_news", "daily_briefing", "morning_briefing"):
            params["language"] = _user_lang

        # Execute action first (if any)
        action_message = ""
        if action and action not in ("none", "agent_task"):
            if action == "set_mode":
                _m = str(params.get("mode", "")).lower()
                if _m in ("serious", "professional", "office", "orb"):
                    _m = "serious"
                elif _m in ("interactive", "avatar", "normal", "casual"):
                    _m = "interactive"
                changed = False
                if _m in ("serious", "interactive") and hasattr(self.ui, "set_mode"):
                    try:
                        changed = self.ui.set_mode(_m)
                    except Exception:
                        changed = False
                if not reply:
                    reply = (f"{_m.capitalize()} mode on kar diya." if changed
                             else f"Main pehle se {_m} mode mein hoon.")
            elif action == "clear_history":
                self.ai_brain.clear_history()
            else:
                long_actions = ["identify_music", "react_to_screen", "read_screen", "browser_agent_task", "search_file", "play_youtube", "spotify_play_song"]
                if action in long_actions and reply:
                    self.ui.schedule(self.ui.set_text, f"?? {reply}")
                    self.ui.schedule(self.ui.show_chat_bubble, reply, 6.0)
                    self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
                    current_voice = self.desktop_control.language.get_voice()
                    self.voice_output.speak(reply, voice=current_voice)

                # Dock live-activity: show a "watching Shweta work" chip while a
                # longer agent task runs (no-op in avatar mode).
                _activity_kind = {
                    "order_food": ("order", "Order dhoondh rahi hoon…"),
                    "book_flight": ("flight", "Flights dekh rahi hoon…"),
                    "browser_agent_task": ("browser", "Web par kaam kar rahi hoon…"),
                    "multi_browser_task": ("browser", "Kai tabs chala rahi hoon…"),
                    "read_screen": ("screen", "Screen padh rahi hoon…"),
                    "react_to_screen": ("screen", "Screen dekh rahi hoon…"),
                    "search_file": ("search", "File dhoondh rahi hoon…"),
                    "identify_music": ("search", "Gaana pehchaan rahi hoon…"),
                }.get(action)
                if _activity_kind:
                    self.ui.schedule(self.ui.set_activity, _activity_kind[0], _activity_kind[1], -1)

                result = self.desktop_control.execute(action, params)
                logger.info(f"Action result: {result}")
                if result.get("status") == "error":
                    reply = result.get("message") or "Action complete nahi hua."

                # Dock updates after the action runs (all no-ops in avatar mode).
                try:
                    if action in ("play_youtube", "spotify_play_song"):
                        _song = str(params.get("query", "")).strip() or "Music"
                        _src = "Spotify" if action == "spotify_play_song" else "YouTube"
                        _c1, _c2 = ("#1DB954", "#1ed760") if action == "spotify_play_song" else ("#ff3b30", "#ff9500")
                        self.ui.schedule(self.ui.set_now_playing, _song, _src, _c1, _c2)
                        self._start_lyrics(_song)
                    elif action == "set_timer":
                        _secs = int(params.get("seconds", 0))
                        if _secs > 0:
                            self.ui.schedule(self.ui.set_timer_display, "Timer", _secs)
                    elif _activity_kind:
                        self.ui.schedule(self.ui.clear_activity)
                except Exception:
                    pass

                # Handle confirmation-needed actions
                if result.get("status") == "confirm_needed":
                    self.ui.schedule(self.ui.set_text, result["message"])
                    # Dock approve card (Haan/Nahi) — no-op in avatar mode.
                    if hasattr(self.ui, "ask_confirm"):
                        self.ui.schedule(self.ui.ask_confirm, result["message"], "")
                    self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
                    current_voice = self.desktop_control.language.get_voice()
                    self.voice_output.speak(result["message"], voice=current_voice, callback=self._on_speaking_done)
                    self._pending_confirm = {"action": action, "params": params}
                    self._is_processing = False
                    return

                # Track the last-opened app so a later "band kar do" can close it.
                if result.get("status") == "success":
                    if action == "open_app":
                        self._last_opened_app = params.get("app_name")
                    elif action in ("close_app", "close_window"):
                        self._last_opened_app = None

                # If action returned useful info, use that as reply
                if result.get("status") == "success" and result.get("message"):
                    action_message = result["message"]

        # For info actions: use action result as the spoken reply
        info_actions = ["get_crypto_price", "get_stock_market", "get_news", "get_gold_price",
                        "get_battery", "get_ram_usage", "get_storage", "get_weather",
                        "get_cpu_usage", "get_wifi_status", "get_system_info", "get_time",
                        "get_date", "list_files", "search_file", "list_notes", "daily_briefing",
                        "morning_briefing", "browser_agent_task", "react_to_screen", "read_screen", "identify_music"]
        if action in info_actions and action_message:
            clean_msg = action_message.replace("📈", "").replace("📉", "").replace("🥇", "").replace("🥈", "").replace("🔋", "").replace("💾", "").replace("🖥️", "").replace("💿", "").replace("📝", "").replace("🕐", "").replace("🌤", "").strip()
            import re
            clean_msg = re.sub(r'[\{\}\[\]\"\']', '', clean_msg)
            # Browser agent needs max length, Screen Reactions should NOT be truncated
            max_len = 500 if action == "browser_agent_task" else 10000
            if len(clean_msg) > max_len:
                clean_msg = clean_msg[:max_len]
            reply = clean_msg

        # Speak the reply (once only)
        logger.info(f"[Speaking] final_reply='{reply[:150]}'" if reply else "[Speaking] (no reply)")
        if reply:
            if action in ("react_to_screen", "read_screen"):
                import random
                # Add a physical reaction for screen content
                anims = ["look_around", "head_tilt_left", "head_tilt_right", "nod"]
                extracted_emotion = result.get("emotion") if isinstance(result, dict) else None
                if not extracted_emotion or extracted_emotion not in ["happy", "sad", "angry", "surprised", "relaxed", "neutral", "joy", "fun", "sorrow", "bored", "sleepy", "think", "wink", "pout", "scared"]:
                    extracted_emotion = random.choice(["happy", "curious", "surprised"])
                self.ui.schedule(self.ui.trigger_idle_animation, random.choice(anims))
                self.ui.schedule(self.ui.set_emotion, extracted_emotion, 0.7)

            self.ui.schedule(self.ui.set_text, f"💬 {reply}")
            self.ui.schedule(self.ui.show_chat_bubble, reply, 6.0)
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
            current_voice = self.desktop_control.language.get_voice()
            self.voice_output.speak(reply, voice=current_voice, callback=self._on_speaking_done)
        else:
            self._is_processing = False
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
            self.ui.schedule(self.ui.hide_chat_bubble)

    def _on_speaking_done(self) -> None:
        """Callback when TTS finishes speaking."""
        import time
        self._is_processing = False
        self._is_idle_talking = False
        self._last_activity_time = time.time()
        self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)

    def _on_agent_event(self, event: AgentEvent) -> None:
        """
        Called by AgentLoop for every step/task event.
        Speaks progress updates and updates avatar state/emotion.
        """
        spoken = (event.spoken or "").strip()
        emotion = event.emotion or "neutral"
        etype = event.event_type

        # Update avatar emotion
        if emotion and emotion != "neutral":
            self.ui.schedule(self.ui.set_emotion, emotion, 0.7)

        if etype == EventType.CONFIRM_NEEDED:
            # Agent is waiting for user confirmation (HIGH-risk action)
            self._pending_agent_confirm = event.task_id
            self._pending_confirm = None  # clear old-style confirm
            if spoken:
                self.ui.schedule(self.ui.set_text, f"❓ {spoken}")
                self.ui.schedule(self.ui.show_chat_bubble, spoken, 8.0)
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
                current_voice = self.desktop_control.language.get_voice()
                self.voice_output.speak(spoken, voice=current_voice,
                                        callback=self._on_speaking_done)
            return

        if etype in (EventType.TASK_DONE, EventType.TASK_FAILED):
            self._is_processing = False
            if spoken:
                self.ui.schedule(self.ui.set_text, f"💬 {spoken}")
                self.ui.schedule(self.ui.show_chat_bubble, spoken, 6.0)
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
                current_voice = self.desktop_control.language.get_voice()
                self.voice_output.speak(spoken, voice=current_voice,
                                        callback=self._on_speaking_done)
            else:
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
            return

        # Progress narration for STEP_DONE / VOICE_UPDATE / PLAN_CREATED
        if spoken and etype in (EventType.STEP_DONE, EventType.VOICE_UPDATE,
                                 EventType.PLAN_CREATED, EventType.STEP_FAILED):
            self.ui.schedule(self.ui.set_text, f"⚙ {spoken}")
            self.ui.schedule(self.ui.show_chat_bubble, spoken, 3.0)
            # Speak short updates without blocking (no callback — processing continues)
            current_voice = self.desktop_control.language.get_voice()
            self.voice_output.speak(spoken, voice=current_voice)

    def _init_idle_timer(self) -> None:
        """Initialize the background checker for idle state."""
        from PyQt5.QtCore import QTimer
        self._idle_timer = QTimer(self.ui)
        self._idle_timer.setInterval(5000)  # Check every 5 seconds for responsive micro-expressions
        self._idle_timer.timeout.connect(self._check_idle_activity)
        self._idle_timer.start()
        self._idle_tier = 0

    def _check_idle_activity(self) -> None:
        """Check if user has been inactive for too long and trigger tiered idle behavior."""
        import time
        # If Shweta is actively processing, listening, speaking, or if music is active, reset activity timer
        if self._is_processing or self._is_listening or self.voice_output.is_speaking or self._is_music_active:
            self._last_activity_time = time.time()
            self._idle_tier = 0
            return

        idle_duration = time.time() - self._last_activity_time

        # Professional presence: Shweta stays visually alive while idle but NEVER
        # talks unprompted (no "bore ho rahi hoon" / "chai ka time" chatter).
        # Tier 2: > 60s — a calm micro-expression (relaxed/think), silent
        if idle_duration >= 60 and self._idle_tier < 2:
            self._idle_tier = 2
            self._trigger_micro_expression()
        # Tier 1: > 30s — subtle micro-expression, silent
        elif idle_duration >= 30 and self._idle_tier < 1:
            self._idle_tier = 1
            self._trigger_micro_expression()
        # Ambient: subtle look-around / breathing animation, silent
        elif idle_duration >= 10 and int(idle_duration) % 15 < 5:
            import random
            if random.random() < 0.3:
                self._trigger_ambient_animation()

    def _trigger_ambient_animation(self) -> None:
        """Trigger subtle ambient animations like looking around or sighing."""
        import random
        anims = ['look_around', 'head_tilt_left', 'head_tilt_right', 'sigh', 'stretch']
        anim = random.choice(anims)
        self.ui.schedule(lambda: self.ui.trigger_idle_animation(anim))

    def _trigger_micro_expression(self) -> None:
        """Trigger a facial micro-expression without speaking."""
        import random
        exprs = [
            ('curious', 0.4, 3.0),
            ('slight_smile', 0.5, 4.0),
            ('sleepy', 0.6, 2.5),
            ('think', 0.5, 3.5),
            ('eyebrow_raise', 0.6, 2.0)
        ]
        expr, intensity, duration = random.choice(exprs)
        self.ui.schedule(lambda: self.ui.trigger_micro_expression(expr, intensity, duration))

    def _handle_special_commands(self, text: str) -> bool:
        """
        Handle special built-in commands.

        Args:
            text: User input text.

        Returns:
            True if a special command was handled.
        """
        text_lower = text.lower().strip()

        # === UI MODE SWITCH (Serious orb <-> Interactive avatar) ===
        _serious_triggers = ["serious mode", "professional mode", "office mode", "orb mode",
                             "serious mod", "professional mod", "serious ho ja", "professional ban"]
        _interactive_triggers = ["interactive mode", "avatar mode", "normal mode", "avatar dikha",
                                "interactive mod", "avatar mod", "casual mode", "ghar wala mode"]
        _mode_req = None
        if any(t in text_lower for t in _serious_triggers):
            _mode_req = "serious"
        elif any(t in text_lower for t in _interactive_triggers):
            _mode_req = "interactive"
        if _mode_req:
            changed = False
            if hasattr(self.ui, "set_mode"):
                try:
                    changed = self.ui.set_mode(_mode_req)
                except Exception:
                    changed = False
            if _mode_req == "serious":
                reply = "Serious mode on kar diya." if changed else "Main pehle se serious mode mein hoon."
            else:
                reply = "Interactive mode on kar diya." if changed else "Main pehle se interactive mode mein hoon."
            self.ui.schedule(self.ui.show_chat_bubble, reply, 4.0)
            self.voice_output.speak(reply, callback=self._on_speaking_done)
            self._is_processing = False
            return True

        # === MUSIC PLAYBACK CONTROL (when a song/video is playing) ===
        # Route volume/skip/stop to the TAB/media, not system volume or closing
        # the whole browser. Only kicks in while music is active.
        if getattr(self, '_is_music_active', False):
            _vol_up = ["volume bada", "volume badha", "awaz bada", "awaaz bada", "sound bada",
                       "volume zyada", "volume up", "louder", "tej kar", "awaz tej"]
            _vol_down = ["volume kam", "awaz kam", "awaaz kam", "sound kam", "volume down",
                         "volume ghata", "dhima", "halka kar"]
            _skip = ["skip", "next", "agla", "aage wala", "agla gana", "agla gaana",
                     "dusra gana", "change kar", "badal de"]
            _pause = ["band kar", "bandh kar", "stop", "ruk", "ruko", "roko", "pause",
                      "rok de", "thehra", "chup kar", "gana band", "gaana band"]
            _mute = ["mute", "silent kar"]
            media_action = None
            if any(w in text_lower for w in _vol_up):
                media_action, say = "media_volume_up", "Gaane ki volume badha di."
            elif any(w in text_lower for w in _vol_down):
                media_action, say = "media_volume_down", "Gaane ki volume kam kar di."
            elif any(w in text_lower for w in _skip):
                media_action, say = "media_next", "Agla gana chala rahi hoon."
            elif any(w in text_lower for w in _mute):
                media_action, say = "media_mute", "Mute kar diya."
            elif any(w in text_lower for w in _pause):
                media_action, say = "media_play_pause", "Gana rok diya."
            if media_action:
                self.desktop_control.execute(media_action, {})
                # Stop the karaoke lyric scroll when the song is paused/stopped.
                if media_action in ("media_play_pause",):
                    self._lyrics_token = None
                    if hasattr(self.ui, "clear_now_playing"):
                        self.ui.schedule(self.ui.clear_now_playing)
                self.ui.schedule(self.ui.show_chat_bubble, say, 3.0)
                self.voice_output.speak(say, callback=self._on_speaking_done)
                self._is_processing = False
                return True

        # === BOREDOM COMPANION ===
        # When the user is bored, Shweta engages like a friend (offers a joke,
        # music, a game or a chat) instead of a dry one-liner.
        _bored_triggers = ["bore ho raha", "bore ho rahi", "bored ho", "boring lag", "mujhe bore",
                           "bor ho raha", "mann nahi lag", "man nahi lag", "time pass karau",
                           "kuch karne ka mann"]
        if any(t in text_lower for t in _bored_triggers):
            import random
            busters = [
                "Arre bore mat ho! Ek mast joke sunau, ya koi acha gaana laga doon?",
                "Chalo kuch interesting karte hain — gaana sunoge ya ek fun fact batau?",
                "Bordem kaisa! Main hoon na. Bolo — joke, gaana, ya koi game khelein?",
                "Aise kaise bore! Chal ek riddle solve karte hain saath mein?",
                "Main tera mood theek karti hoon — gaana chala doon ya thodi baatein karein?",
            ]
            reply = random.choice(busters)
            self.ui.schedule(self.ui.set_emotion, "playful", 0.8)
            self.ui.schedule(self.ui.set_text, f"💬 {reply}")
            self.ui.schedule(self.ui.show_chat_bubble, reply, 6.0)
            self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
            self.voice_output.speak(reply, callback=self._on_speaking_done)
            self._is_processing = False
            return True

        # Handle confirmation for agent HIGH-risk actions
        if getattr(self, '_pending_agent_confirm', None):
            confirm_words = ["haan", "yes", "kar do", "karo", "confirm", "ok", "haan karo"]
            cancel_words = ["nahi", "no", "cancel", "mat karo", "ruko", "na"]
            if any(w in text_lower for w in confirm_words):
                task_id = self._pending_agent_confirm
                self._pending_agent_confirm = None
                self.orchestrator.resolve_confirmation(task_id, confirmed=True)
                reply = "Theek hai, kar rahi hoon!"
                self.ui.schedule(self.ui.set_text, reply)
                self.voice_output.speak(reply, callback=self._on_speaking_done)
                return True
            elif any(w in text_lower for w in cancel_words):
                task_id = self._pending_agent_confirm
                self._pending_agent_confirm = None
                self.orchestrator.resolve_confirmation(task_id, confirmed=False)
                reply = "Theek hai, nahi karti."
                self.ui.schedule(self.ui.set_text, reply)
                self.voice_output.speak(reply, callback=self._on_speaking_done)
                return True

        # Handle confirmation for pending destructive actions (legacy path)
        if hasattr(self, '_pending_confirm') and self._pending_confirm:
            confirm_words = ["haan", "yes", "kar do", "karo", "confirm", "ok"]
            cancel_words = ["nahi", "no", "cancel", "mat karo", "ruko"]

            if any(w in text_lower for w in confirm_words):
                pending = self._pending_confirm
                self._pending_confirm = None
                # Execute the confirmed action
                if pending["action"] == "shutdown_pc":
                    from assistant.skills import system
                    system.shutdown_pc()
                    reply = "PC shutdown ho raha hai!"
                elif pending["action"] == "restart_pc":
                    from assistant.skills import system
                    system.restart_pc()
                    reply = "PC restart ho raha hai!"
                self.ui.schedule(self.ui.set_text, reply)
                self.voice_output.speak(reply)
                return True
            elif any(w in text_lower for w in cancel_words):
                self._pending_confirm = None
                self.ui.schedule(self.ui.set_text, "कैंसिल कर दिया।")
                self.voice_output.speak("ठीक है, कैंसिल कर दिया।")
                return True

        # === DIRECT EMOTION SHORTCUTS (no LLM needed) ===
        _emotion_map = {
            "khush": "happy", "khushi": "happy", "happy": "happy", "mast": "happy",
            "sad": "sad", "udaas": "sad", "dukhi": "sad",
            "gussa": "angry", "angry": "angry", "naraaz": "angry",
            "surprised": "surprised", "hairan": "surprised", "shocked": "surprised",
            "relax": "relaxed", "aaram": "relaxed", "chill": "relaxed",
            "think": "think", "soch": "think", "socho": "think", "sochna": "think",
            "curious": "curious", "curiosity": "curious",
            "wink": "wink", "winked": "wink", "winking": "wink",
            "pout": "pout",
            "bored": "bored", "bore": "bored",
            "neend": "sleepy", "nind": "sleepy", "sojaao": "sleepy", "sleepy": "sleepy",
            "playful": "playful", "mazaak": "playful", "masti": "playful", "mazak": "playful",
            "neutral": "neutral", "normal": "neutral",
        }
        # Word-based match so "masti" doesn't collide with "mast", etc.
        import re as _re_em
        _emotion_words = set(_re_em.findall(r'[a-z]+', text_lower))
        for keyword, emotion in _emotion_map.items():
            if keyword in _emotion_words:
                self.ui.schedule(self.ui.set_emotion, emotion, 0.85)
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
                reply_map = {
                    "happy": "haan, khush hoon!", "sad": "oh, thoda udaas hoon.",
                    "angry": "hmm, naraaz hoon.", "surprised": "oh! surprised hoon.",
                    "relaxed": "chill kar rahi hoon.", "think": "soch rahi hoon.",
                    "curious": "curious hoon!", "wink": "hehe.", "pout": "hmm.",
                    "bored": "thoda bore ho rahi hoon.", "sleepy": "neend aa rahi hai.",
                    "playful": "hehe, masti ka mood hai!", "neutral": "theek hoon.",
                }
                reply = reply_map.get(emotion, "theek hai.")
                self.ui.schedule(self.ui.show_chat_bubble, reply, 3.0)
                self.voice_output.speak(reply, callback=self._on_speaking_done)
                self._is_processing = False
                return True

        # Quit commands
        quit_phrases = ["band karo", "bye bye", "goodbye", "quit", "exit", "band ho jao"]
        for phrase in quit_phrases:
            if phrase in text_lower:
                farewell = "चल बाय! अपना ख्याल रखना।"
                self.ui.schedule(self.ui.set_text, farewell)
                self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
                self.voice_output.speak(
                    farewell,
                    callback=lambda: self.ui.schedule(self.ui._close)
                )
                return True

        return False

    def _on_timer_complete(self, timer_id: str, message: str) -> None:
        """
        Callback when a timer/reminder completes.

        Args:
            timer_id: The completed timer's ID.
            message: The timer message.
        """
        import random

        # Determine if it's a timer or a reminder
        is_reminder = False
        task_text = message

        try:
            with self.desktop_control.timer_manager._lock:
                timer_info = self.desktop_control.timer_manager._timers.get(timer_id)
                if timer_info:
                    is_reminder = (timer_info.get("type") == "reminder")
        except Exception:
            pass

        if not is_reminder and message.startswith("Reminder:"):
            is_reminder = True

        if is_reminder:
            # Extract the actual task from message like "Reminder: study"
            if message.startswith("Reminder:"):
                task_text = message[len("Reminder:"):].strip()

            roasts = [
                f"Arey sun! Tujhe yaad dilana tha: {task_text}. Chal ab nakhre chhod aur jaldi se ye kar!",
                f"Tujhe bada yaad dilana padta hai re! Chal jaldi se kaam kar: {task_text}.",
                f"Oye! Aloo bhujia khana band kar aur jaldi se ye kaam kar: {task_text}. Kab se wait kar rahi hoon!",
                f"Dekho ji, tumhara reminder baj raha hai: {task_text}. Baad me mat bolna ki main batana bhool gayi!",
                f"Arey yaar, kitne reminders lagate ho! Chalo ab jaldi se karo: {task_text}."
            ]
            final_message = random.choice(roasts)
            ui_message = f"Reminder: {task_text}"
        else:
            roasts = [
                "Uth jaa re lazy bones! Kab tak soyega? PC tera raasta dekh raha hai!",
                "Suno re! Jo timer lagaya tha wo khatam ho gaya. Ab kaam shuru karo, nakhre mat dikhao!",
                "Chalo chalo, break over! Tumhara timer kab ka baj chuka hai, ab mehnat karo thodi!",
                "Ding dong! Timer khatam! Chalo ab jaldi se screen pe dhyan do, idhar udhar mat dekho!",
                "Arey! Timer baj gaya re baba! Ab toh kaam shuru kar do, ya bas vibing hi karte rahoge?"
            ]
            final_message = random.choice(roasts)
            ui_message = "Timer complete!"

        self.ui.schedule(self.ui.set_text, f"⏰ {ui_message}")
        self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_SPEAKING)
        self.voice_output.speak(
            final_message,
            callback=lambda: self.ui.schedule(self.ui.set_state, AvatarWindow.STATE_IDLE)
        )

    def _start_telegram_bot(self) -> None:
        """Start Telegram bot in background thread."""
        try:
            def _desktop_action(action, params):
                return self.desktop_control.execute(action, params)

            def _ai_jawab(text):
                return self.ai_brain.think(text, language_manager=self.desktop_control.language)

            def _bolna(text):
                self.voice_output.speak(text)

            self.telegram_bot = ShwetaTelegramBot(
                desktop_action_fn=_desktop_action,
                ai_brain_fn=_ai_jawab,
                bolna_fn=_bolna
            )
            self.telegram_bot.start_in_thread()
        except Exception as e:
            logger.warning(f"Telegram bot start failed: {e}")

    def _register_hotkeys(self) -> None:
        """Register global hotkeys using keyboard library."""
        try:
            import keyboard

            keyboard.add_hotkey(
                "ctrl+shift+a",
                self._on_mic_click,
                suppress=False
            )
            keyboard.add_hotkey(
                "ctrl+shift+q",
                lambda: self.ui.schedule(self.ui._close),
                suppress=False
            )
            logger.info("Global hotkeys registered: Ctrl+Shift+A (listen), Ctrl+Shift+Q (quit)")
        except ImportError:
            logger.warning("keyboard library not available — hotkeys disabled.")
        except Exception as e:
            logger.warning(f"Failed to register hotkeys: {e}")

    def _start_wake_word(self) -> None:
        """Start wake word detection in separate process (no mic conflict)."""
        try:
            from assistant.skills.wakeword import WakeWordManager
            import threading

            def on_wake():
                # Echo Cancellation: Ignore wake word if Shweta is already processing, listening, or speaking.
                # This prevents her own voice from triggering the wake word and interrupting herself mid-sentence.
                if getattr(self, '_is_processing', False) or getattr(self, '_is_listening', False) or self.voice_output.is_speaking:
                    logger.info("[WakeWord] Ignored — Shweta is busy (speaking/processing).")
                    return
                # Visual feedback
                self.ui.schedule(self.ui.set_emotion, "happy", 0.6)
                self.ui.schedule(self.ui.show_chat_bubble, "Haan bolo!", 3.0)
                # No audio ding — Shweta's voice reply is the feedback
                # Trigger listen flow
                self.ui.schedule(self._on_mic_click)

            self._wake_manager = WakeWordManager(
                on_wake_callback=on_wake,
                sensitivity=0.5
            )
            self._wake_manager.start()

            # Process health monitor (auto-restart if crashed)
            def _wake_health_monitor():
                import time
                while getattr(self, '_wake_manager', None):
                    if not self._wake_manager.is_running():
                        logger.warning("WakeWord process died! Auto-restarting...")
                        try:
                            self._wake_manager.start()
                        except Exception as e:
                            logger.error(f"Failed to restart WakeWord: {e}")
                    time.sleep(10)

            threading.Thread(target=_wake_health_monitor, daemon=True, name="WakeMonitor").start()

        except Exception as e:
            logger.warning(f"Wake word not available: {e}")

    def _begin_shutdown(self) -> None:
        """Stop background producers before the Qt window is destroyed."""
        if self._shutting_down:
            return
        self._shutting_down = True
        self._is_listening = False
        self._is_processing = False
        try:
            self.voice_input.stop()
        except Exception as e:
            logger.debug(f"Voice input shutdown skipped: {e}")
        try:
            self.voice_output.stop()
        except Exception as e:
            logger.debug(f"Voice output shutdown skipped: {e}")
        if hasattr(self, "_wake_manager"):
            self._wake_manager.stop()
        if hasattr(self, "proactive_manager"):
            self.proactive_manager.stop()

    def _vitals_loop(self) -> None:
        """Push live time + battery to the dock, and live CPU/RAM/disk to the
        System-monitor tab, every ~5s (all no-ops in avatar mode)."""
        import time as _t
        _psutil = None
        try:
            import psutil as _psutil
            _psutil.cpu_percent(interval=None)  # prime the non-blocking reading
        except Exception:
            _psutil = None
        _last_vitals = 0.0
        _last_weather = 0.0
        while not getattr(self, "_shutting_down", False):
            try:
                # System monitor — CPU / RAM / disk (every ~5s)
                if _psutil is not None:
                    try:
                        cpu = _psutil.cpu_percent(interval=None)
                        ram = _psutil.virtual_memory().percent
                        try:
                            disk = _psutil.disk_usage("C:\\").percent
                        except Exception:
                            disk = _psutil.disk_usage("/").percent
                        net = None
                        try:
                            io = _psutil.net_io_counters()
                            prev = getattr(self, "_net_prev", None)
                            self._net_prev = (io.bytes_recv, io.bytes_sent, _t.time())
                            if prev:
                                dt = max(0.5, self._net_prev[2] - prev[2])
                                down = (io.bytes_recv - prev[0]) / dt / 1e6
                                up = (io.bytes_sent - prev[1]) / dt / 1e6
                                net = f"↓ {down:.1f} ↑ {up:.1f} MB/s"
                        except Exception:
                            net = None
                        self.ui.schedule(self.ui.set_monitor, cpu, ram, disk, net)
                    except Exception:
                        pass

                # Time + battery vitals (every ~30s)
                if _t.time() - _last_vitals >= 30:
                    _last_vitals = _t.time()
                    batt = None
                    if _psutil is not None:
                        try:
                            b = _psutil.sensors_battery()
                            if b is not None:
                                batt = f"{int(b.percent)}%" + ("⚡" if b.power_plugged else "")
                        except Exception:
                            batt = None
                    now = _t.strftime("%I:%M %p").lstrip("0")
                    self.ui.schedule(self.ui.set_vitals, now, batt, None)

                # Live weather — city + temp + animated condition (every ~10 min)
                if _t.time() - _last_weather >= 600:
                    _last_weather = _t.time()
                    try:
                        from assistant.skills.weather import get_weather
                        from config import DEFAULT_CITY
                        w = get_weather(DEFAULT_CITY)
                        if w.get("status") == "success":
                            self.ui.schedule(self.ui.set_weather, w.get("city"),
                                             w.get("temp_value"), w.get("code"))
                    except Exception:
                        pass
            except Exception:
                pass
            _t.sleep(5)

    def _media_watch_loop(self) -> None:
        """Reflect whatever audio is playing system-wide (Spotify, YouTube, any
        app) in the dock's Music tab — so the player shows even when the user
        starts music themselves. Needs winsdk; no-op in avatar mode."""
        import time as _t
        try:
            from assistant.skills import media_session as ms
            from assistant.skills.lyrics import fetch_synced_lyrics
        except Exception:
            return
        if not ms.available():
            return
        last_title = None
        lines = None
        last_cur = -2
        inactive_samples = 0
        while not getattr(self, "_shutting_down", False):
            try:
                np = ms.get_now_playing("any")
                if not self._is_music_active or (np and np.get("playing")):
                    inactive_samples = 0
                else:
                    inactive_samples += 1
                    # Allow time for a newly requested track to register in Windows.
                    if inactive_samples >= 5:
                        self._on_music_vibe("stop", 0)
                        inactive_samples = 0
                if np and np.get("title"):
                    title = np.get("title", ""); artist = np.get("artist", "")
                    if title != last_title:
                        last_title = title; last_cur = -2; lines = None
                        src = _source_name(np.get("source", ""))
                        self.ui.schedule(self.ui.set_now_playing, title, artist, "#1DB954", "#1ed760", src)
                        # fetch synced lyrics for the new track (best-effort)
                        try:
                            key = (title + " " + artist).strip()
                            lines, _ = fetch_synced_lyrics(key)
                            logger.info("[MediaWatch] track='%s' synced=%s", key, bool(lines))
                        except Exception:
                            lines = None
                        # feed the expanded Apple-style full-screen scroller
                        self.ui.schedule(self.ui.set_lyrics_full, lines)
                        if not lines:
                            # no synced lyrics → leave the lyric line empty (the song
                            # card already shows title/artist), so it doesn't look stuffed
                            self.ui.schedule(self.ui.set_lyric, "", "", "")
                    pos = np.get("position", 0.0); dur = np.get("duration", 0.0)
                    if dur and dur > 0:
                        self.ui.schedule(self.ui.set_music_progress, pos, dur)
                    # scroll synced lyrics to the live position
                    if np.get("playing") and lines:
                        cur = -1
                        for i, (tt, _ln) in enumerate(lines):
                            if tt <= pos:
                                cur = i
                            else:
                                break
                        if cur != last_cur:
                            last_cur = cur
                            if cur < 0:
                                self.ui.schedule(self.ui.set_lyric, "", "♪", lines[0][1])
                            else:
                                nxt = lines[cur + 1][1] if cur + 1 < len(lines) else ""
                                self.ui.schedule(self.ui.set_lyric, "", lines[cur][1], nxt)
                else:
                    if last_title is not None:
                        last_title = None; lines = None
                        self.ui.schedule(self.ui.clear_now_playing)
                        self.ui.schedule(self.ui.set_lyrics_full, None)
            except Exception:
                pass
            _t.sleep(0.6)

    def run(self) -> None:
        """Start the assistant (blocks on PyQt5 main loop)."""
        logger.info(f"{ASSISTANT_NAME} is ready!")
        threading.Thread(target=self._vitals_loop, daemon=True, name="VitalsLoop").start()
        threading.Thread(target=self._media_watch_loop, daemon=True, name="MediaWatch").start()
        # NOTE: the launch greeting (spoken hello) is handled by
        # _startup_greet_or_briefing — the avatar's peek + hand wave auto-plays in
        # viewer.html. (A second spoken greeting here caused the "namaste" twice.)
        self.ui.run()

        # Cleanup on exit
        self.desktop_control.timer_manager.cancel_all()
        if hasattr(self, '_wake_manager'):
            self._wake_manager.stop()
        if hasattr(self, 'proactive_manager'):
            self.proactive_manager.stop()
        logger.info(f"{ASSISTANT_NAME} shut down.")


def main() -> None:
    """Application entry point."""
    try:
        try:
            import sounddevice as sd
            from colorama import Fore, Style
            
            # --- BLUETOOTH AUTO-SYNC LOGIC ---
            default_out_id = sd.default.device[1]
            default_out = sd.query_devices(default_out_id)
            out_name = default_out['name'].lower()
            
            ignore_words = {'headphones', 'headset', 'speaker', 'speakers', 'microphone', 'mic', 'array', 'audio', 'default', 'device', 'stereo', 'mix', 'realtek', 'high', 'definition'}
            out_words = set(out_name.replace('(', ' ').replace(')', ' ').split())
            out_keywords = out_words - ignore_words
            
            matched_in_id = None
            best_match_score = 0
            devices = sd.query_devices()
            
            if out_keywords:
                for i, dev in enumerate(devices):
                    if dev['max_input_channels'] > 0:
                        in_name = dev['name'].lower()
                        in_words = set(in_name.replace('(', ' ').replace(')', ' ').split())
                        score = len(out_keywords.intersection(in_words))
                        if score > 0 and score > best_match_score:
                            if dev['hostapi'] == default_out['hostapi']:
                                score += 0.5
                            best_match_score = score
                            matched_in_id = i
                            
            if matched_in_id is not None and matched_in_id != sd.default.device[0]:
                sd.default.device = (matched_in_id, default_out_id)
                auto_sync_msg = f"{Fore.GREEN}? Bluetooth Auto-Sync: Linked Mic to Speaker!{Style.RESET_ALL}\n"
            else:
                auto_sync_msg = ""
            # ---------------------------------
            
            input_device = sd.query_devices(sd.default.device[0])['name']
            output_device = sd.query_devices(sd.default.device[1])['name']
            
            print("\n" + "="*60)
            if auto_sync_msg:
                print(auto_sync_msg, end="")
            print(f"{Fore.CYAN}?? ACTIVE MICROPHONE (Input)  : {Fore.YELLOW}{input_device}{Style.RESET_ALL}")
            print(f"{Fore.CYAN}?? ACTIVE SPEAKER (Output)    : {Fore.YELLOW}{output_device}{Style.RESET_ALL}")
            print("="*60 + "\n")
        except Exception as e:
            print(f"Could not setup/print audio devices: {e}")
            
        # === ACTIVATION CHECK (before anything else) ===
        # In dev mode (no bundle file) this is skipped automatically
        import os
        if os.getenv("SHWETA_BETA_MODE") != "1" and not setup_activation():
            logger.info("Activation cancelled — exiting.")
            sys.exit(0)

        app = ShwetaAssistant()
        app.run()
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
