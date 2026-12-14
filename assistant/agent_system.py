"""Multi-agent brain for Shweta.

The assistant has one coordinator and several focused agents.  Agents share the
same short conversation context and persistent user memory, but each one gets a
small role-specific instruction set.  The coordinator always returns the
response shape consumed by ``main.py``.
"""

from __future__ import annotations

import concurrent.futures
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

from openai import OpenAI
from groq import Groq

from config import DEFAULT_CITY, SYSTEM_PROMPT
from assistant.ai_brain import KNOWN_ACTIONS
from assistant.skills.personality import MemoryStore

logger = logging.getLogger(__name__)

# --- Latency tuning ---------------------------------------------------------
# Hard cap on every LLM call so one slow/hung provider can never freeze the
# whole reply (the OpenAI SDK default is 600s). Replies are 1-2 sentences, so a
# small token budget also speeds generation. Fast providers are raced in
# parallel (first valid wins); paid/slow ones stay as a sequential fallback.
LLM_TIMEOUT = 10.0         # ceiling per provider call (Gemini rejects <10s deadlines)
REPLY_TIMEOUT = 15.0       # shared budget across the race and all fallback providers
MAX_TOKENS = 180           # 1-2 sentence JSON reply needs far less than 420
RACE_PROVIDERS = ("gemini_hub", "groq")   # free + fast → race these together


AGENT_INSTRUCTIONS = {
    "friend": (
        "Tu Shweta hai, ek warm aur professional AI assistant. Dhyan se sun, "
        "context yaad rakh, short natural Hinglish me reply kar — polite aur helpful. "
        "No slang (yaar/bhai). User ko judge mat kar. Sirf baat ho to action mat lo."
    ),
    "desktop": (
        "Tu desktop operator hai. User ki intent ko exact action me badal. "
        "Action execute karne ke liye dispatch_action use karna compulsory hai. "
        "Params ko sahi keys ke saath bhej aur reply chhota rakho."
    ),
    "researcher": (
        "Tu research agent hai. Online search, comparison, shopping ya current "
        "information ke liye browser_agent_task use kar. Goal me user ki poori "
        "request likh aur result ko simple Hindi me summarize kar."
    ),
    "memory": (
        "Tu memory agent hai. Jab user apna naam, preference, routine, goal ya "
        "important fact bataye to remember_user_info action use kar. Sirf tab "
        "save kar jab user clearly yaad rakhne ko kahe ya fact durable ho."
    ),
    "planner": (
        "Tu planning agent hai. Multi-part request ko samajh kar safest useful "
        "next action choose kar. Multiple browser tasks ke liye multi_browser_task "
        "use kar; destructive action kabhi silently execute mat kar."
    ),
}


def _tool_schema(actions: List[str]) -> List[Dict[str, Any]]:
    """Build provider-neutral tools for all actions exposed by DesktopController."""
    return [
        {
            "type": "function",
            "function": {
                "name": "dispatch_action",
                "description": (
                    "Execute one desktop skill. Use exact action name from the "
                    "allowed list and put arguments in params."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": actions},
                        "params": {
                            "type": "object",
                            "additionalProperties": True,
                            "description": "Arguments required by the action.",
                        },
                        "spoken_reply": {"type": "string"},
                        "emotion": {
                            "type": "string",
                            "enum": [
                                "happy", "sad", "angry", "surprised", "relaxed",
                                "neutral", "joy", "fun", "sorrow", "bored",
                                "sleepy", "think", "wink", "pout", "curious",
                                "playful",
                            ],
                        },
                    },
                    "required": ["action", "params", "spoken_reply", "emotion"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "chat_reply",
                "description": "Reply conversationally without executing a desktop action.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "response_text": {"type": "string"},
                        "emotion": {"type": "string"},
                    },
                    "required": ["response_text", "emotion"],
                },
            },
        },
    ]


class MultiAgentBrain:
    """Coordinator for Shweta's friend, skill, research, memory and planning agents."""

    def __init__(self) -> None:
        self.conversation_history: List[Dict[str, str]] = []
        self._user_context = ""
        self.memory = MemoryStore()
        self._providers: List[tuple[str, Any, str]] = []
        # name -> unix time until which the provider is skipped (set when it
        # returns 429/quota-exhausted, so a dead provider stops wasting a slot).
        self._cooldown: Dict[str, float] = {}
        self._build_providers()
        self._actions = sorted(set(KNOWN_ACTIONS) | {
            "remember_user_info", "react_to_screen", "brightness_up",
            "brightness_down", "set_brightness", "media_exit_fullscreen",
            "media_set_volume", "browser_agent_task", "multi_browser_task",
        })
        self.agent_stats: Dict[str, int] = {name: 0 for name in AGENT_INSTRUCTIONS}

    def _build_providers(self) -> None:
        """Create only configured clients; empty API keys must never be used.
        Priority: Gemini (reliable) → Groq (fast but rate-limited) → GitHub/OpenAI."""
        from assistant.beta_client import credentials
        beta = credentials()
        if beta:
            self._providers.append(("beta", OpenAI(base_url=beta[0] + "/v1",
                api_key=beta[1], max_retries=0), "shweta-beta"))
            return
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        github_key = os.getenv("GITHUB_TOKEN", "").strip()
        groq_key = os.getenv("GROQ_API_KEY", "").strip()
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        freemodel_key = os.getenv("FREEMODEL_API_KEY", "").strip()

        # Gemini first — most reliable, no strict TPM cap
        if gemini_key:
            self._providers.append(("gemini_hub", gemini_key, os.getenv("GEMINI_MODEL", "gemini-2.5-flash")))

        # freemodel.in (OpenAI-compatible) — placed right after Gemini so it becomes
        # the effective primary brain whenever Gemini is rate-limited, giving full
        # replies instead of Groq's terse fallback. Base URL + model come from env so
        # the exact endpoint can be set without code changes.
        if freemodel_key:
            self._providers.append((
                "freemodel", OpenAI(
                    base_url=os.getenv("FREEMODEL_BASE_URL", "https://freemodel.in/v1"),
                    api_key=freemodel_key,
                    max_retries=0,
                ), os.getenv("FREEMODEL_MODEL", "gpt-4o-mini")
            ))

        if openai_key:
            self._providers.append((
                "openai", OpenAI(api_key=openai_key, max_retries=0), "gpt-4o-mini"
            ))
        # Groq last — fast but 8000 TPM cap causes frequent rate limits
        if groq_key:
            self._providers.append((
                "groq", Groq(api_key=groq_key, max_retries=0),
                os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
            ))
        if github_key:
            self._providers.append((
                "github", OpenAI(
                    base_url="https://models.inference.ai.azure.com",
                    api_key=github_key,
                    max_retries=0,
                ), "gpt-4o-mini"
            ))

        if self._providers:
            logger.info(
                "[Agent Hub] Agents ready: %s",
                ", ".join(name for name, _, _ in self._providers),
            )
        else:
            logger.warning("[Agent Hub] No AI provider configured; offline routing enabled.")

    @property
    def status_label(self) -> str:
        if not self._providers:
            return "Offline intent router"
        return "Multi-agent: " + "/".join(name.title() for name, _, _ in self._providers)

    def clear_history(self) -> None:
        self.conversation_history.clear()

    def _select_agent(self, text: str) -> str:
        value = text.lower().strip()
        if any(word in value for word in (
            "yaad rakh", "remember", "bhoolna mat", "mera naam", "meri pasand",
            "my name", "my favorite", "mujhe pasand",
        )):
            return "memory"
        if any(word in value for word in (
            "search", "dhundh", "research", "compare", "comparison", "price",
            "review", "recommend", "amazon", "online", "latest news",
        )):
            return "researcher"
        if any(word in value for word in (
            "aur phir", "then", "saath me", "and also", "multiple", "tabs",
            "ek saath", "plan", "steps",
        )):
            return "planner"
        if any(word in value for word in (
            "order", "swiggy", "zomato", "khana order", "food order",
            "flight", "flights", "ticket book", "flight book",
            # Devanagari + common STT mis-hearings so "फ्लाइट/फ्लाइड बुक करो"
            # and "बिरयानी ऑर्डर करो" still route to the browser action.
            "फ्लाइट", "फ्लाइड", "फ्लाईट", "उड़ान", "विमान", "टिकट बुक",
            "ऑर्डर", "ओर्डर", "स्विगी", "स्विग्गी", "ज़ोमैटो", "जोमैटो",
            "खाना ऑर्डर", "खाना मंगा", "बिरयानी",
        )):
            return "desktop"
        if any(word in value for word in (
            "kholo", "open", "play", "bajao", "lagao", "volume", "file", "folder",
            "screenshot", "weather", "mausam", "timer", "note", "send", "band",
            "close", "lock", "brightness", "youtube", "gana", "music", "time",
            "time kya", "date", "tarikh", "kitna baj",
        )):
            return "desktop"
        return "friend"

    def _context(self, agent: str) -> str:
        memory_context = self.memory.get_prompt_context()
        pieces = [
            f"Current specialist: {agent}",
            AGENT_INSTRUCTIONS[agent],
            "Allowed actions: " + ", ".join(self._actions),
        ]
        if memory_context:
            pieces.append("User memory:\n" + memory_context)
        if self._user_context:
            # Trimmed 2500→800: usage context is background colour, not essential
            # per reply — a smaller slice saves ~400-500 tokens on every brain call.
            pieces.append("Usage context:\n" + self._user_context[-800:])
        return "\n\n".join(pieces)

    def _fast_path(self, text: str, agent: str) -> Optional[Dict[str, Any]]:
        """Handle trivial, unambiguous commands LOCALLY — no LLM call at all.

        This is the biggest credit/latency saver: the most common quick commands
        (time, date, weather, screenshot) are deterministic, so routing them here
        skips the whole brain round-trip (≈7-8k tokens + several seconds on
        freemodel). Returns a result dict on a confident match, else None so the
        message falls through to the full brain. Kept tight on purpose — only
        fires on clear single-intent phrases, never on open-ended conversation."""
        v = text.lower().strip()
        command = re.sub(r"^(?:hey\s+)?(?:shweta|shwetha|श्वेता)[\s,]+", "", v)
        command = command.strip(" .!?।")
        # Content-bearing commands preserve the user's text and need no inference.
        original = re.sub(r"^(?:hey\s+)?(?:shweta|shwetha|श्वेता)[\s,]+",
                          "", text.strip(), flags=re.I)
        reminder = re.fullmatch(
            r"(?:remind me in\s+)?(\d+)\s*"
            r"(minutes?|mins?|hours?|मिनट|घंटे|घंटा)"
            r"\s+(?:to\s+(.+)|(?:baad|बाद)\s+(.+?)\s+(?:yaad dilao|याद दिलाओ))",
            original, flags=re.I)
        if reminder and ("remind me in" in original.lower()
                         or reminder.group(4) is not None):
            minutes = int(reminder.group(1))
            if reminder.group(2).lower().startswith(("hour", "घंट")):
                minutes *= 60
            if minutes > 0:
                return self._result("set_reminder", {
                    "minutes": minutes,
                    "message": (reminder.group(3) or reminder.group(4)).strip(),
                }, "Reminder laga rahi hoon.", "neutral", agent)
        for pattern, action, parameter, reply in (
            (r"(?:type karo|type|टाइप करो|लिखो)\s+(.+)",
             "type_text", "text", "Text type kar rahi hoon."),
            (r"(?:copy to clipboard|clipboard mein copy karo|क्लिपबोर्ड में कॉपी करो)\s+(.+)",
             "copy_to_clipboard", "text", "Clipboard mein copy kar rahi hoon."),
            (r"(?:note karo|note kar lo|नोट करो|नोट कर लो)\s+(.+)",
             "add_note", "text", "Note save kar rahi hoon."),
            (r"(?:search google for|google search)\s+(.+)",
             "open_google", "query", "Google pe search kar rahi hoon."),
            (r"(?:google|गूगल)\s+(?:pe|par|पर|पे)\s+(.+?)\s+(?:search karo|सर्च करो)",
             "open_google", "query", "Google pe search kar rahi hoon."),
        ):
            match = re.fullmatch(pattern, original, flags=re.I)
            if match:
                return self._result(action, {parameter: match.group(1).strip()},
                                    reply, "neutral", agent)
        if re.search(r"(?:^|\s)(?:और|फिर|मत|नहीं|then|and|don't)(?:\s|$)", command):
            return None
        shortcuts = {
            "open google": ("open_google", "Google khol rahi hoon."),
            "ताइम क्यो है": ("get_time", "Abhi ka time dekhti hoon."),
            "विदर क्या है आज का": ("get_weather", "Mausam check karti hoon."),
            "वे दर बताओ": ("get_weather", "Mausam check karti hoon."),
            "close youtube": ("close_youtube", "YouTube tab band kar rahi hoon."),
            "youtube band karo": ("close_youtube", "YouTube tab band kar rahi hoon."),
            "यूट्यूब बंद करो": ("close_youtube", "YouTube tab band kar rahi hoon."),
            "google kholo": ("open_google", "Google khol rahi hoon."),
            "गूगल खोलो": ("open_google", "Google khol rahi hoon."),
            "गूगल ओपन करो": ("open_google", "Google khol rahi hoon."),
            "new tab kholo": ("browser_new_tab", "Naya tab khol rahi hoon."),
            "open new tab": ("browser_new_tab", "Naya tab khol rahi hoon."),
            "close tab": ("browser_close_tab", "Current tab band kar rahi hoon."),
            "tab band karo": ("browser_close_tab", "Current tab band kar rahi hoon."),
            "टैब बंद करो": ("browser_close_tab", "Current tab band kar rahi hoon."),
            "next tab": ("browser_switch_tab", "Agla tab khol rahi hoon."),
            "switch tab": ("browser_switch_tab", "Agla tab khol rahi hoon."),
            "अगला टैब": ("browser_switch_tab", "Agla tab khol rahi hoon."),
            "browser back": ("browser_back", "Pichhle page par ja rahi hoon."),
            "पिछला पेज": ("browser_back", "Pichhle page par ja rahi hoon."),
            "maximize window": ("maximize_window", "Window maximize kar rahi hoon."),
            "window maximize karo": ("maximize_window", "Window maximize kar rahi hoon."),
            "विंडो बड़ी करो": ("maximize_window", "Window maximize kar rahi hoon."),
            "minimize window": ("minimize_window", "Window minimize kar rahi hoon."),
            "window minimize karo": ("minimize_window", "Window minimize kar rahi hoon."),
            "विंडो मिनिमाइज करो": ("minimize_window", "Window minimize kar rahi hoon."),
            "show desktop": ("minimize_all", "Desktop dikha rahi hoon."),
            "desktop dikhao": ("minimize_all", "Desktop dikha rahi hoon."),
            "डेस्कटॉप दिखाओ": ("minimize_all", "Desktop dikha rahi hoon."),
            "switch window": ("switch_window", "Window switch kar rahi hoon."),
            "window badlo": ("switch_window", "Window switch kar rahi hoon."),
            "विंडो बदलो": ("switch_window", "Window switch kar rahi hoon."),
            "snap left": ("snap_left", "Window left mein laga rahi hoon."),
            "snap right": ("snap_right", "Window right mein laga rahi hoon."),
            "task view": ("task_view", "Task view dikha rahi hoon."),
            "नया टैब खोलो": ("browser_new_tab", "Naya tab khol rahi hoon."),
            "refresh page": ("browser_refresh", "Page refresh kar rahi hoon."),
            "page refresh karo": ("browser_refresh", "Page refresh kar rahi hoon."),
            "पेज रिफ्रेश करो": ("browser_refresh", "Page refresh kar rahi hoon."),
            "list notes": ("list_notes", "Notes dekhti hoon."),
            "show my notes": ("list_notes", "Notes dekhti hoon."),
            "mere notes dikhao": ("list_notes", "Notes dekhti hoon."),
            "मेरे नोट्स दिखाओ": ("list_notes", "Notes dekhti hoon."),
            "नोट्स दिखाओ": ("list_notes", "Notes dekhti hoon."),
            "list timers": ("list_timers", "Timers dekhti hoon."),
            "show timers": ("list_timers", "Timers dekhti hoon."),
            "टाइमर दिखाओ": ("list_timers", "Timers dekhti hoon."),
            "timers dikhao": ("list_timers", "Timers dekhti hoon."),
            "system info": ("get_system_info", "System ki jaankari dekhti hoon."),
            "system information": ("get_system_info", "System ki jaankari dekhti hoon."),
            "सिस्टम की जानकारी बताओ": ("get_system_info", "System ki jaankari dekhti hoon."),
        }
        if command in shortcuts:
            action, reply = shortcuts[command]
            return self._result(action, {}, reply, "neutral", agent)
        app_match = re.fullmatch(
            r"(?:open|launch|ओपन)\s+(.+?)|"
            r"(.+?)\s+(?:kholo|khol do|खोलो|खोल दो|ओपन करो)", command)
        if app_match:
            app_name = app_match.group(1) or app_match.group(2)
            app_aliases = {
                "chrome": "chrome", "क्रोम": "chrome",
                "brave": "brave", "ब्रेव": "brave",
                "edge": "edge", "एज": "edge",
                "firefox": "firefox", "फायरफॉक्स": "firefox",
                "discord": "discord", "डिस्कॉर्ड": "discord",
                "whatsapp": "whatsapp", "व्हाट्सएप": "whatsapp",
                "telegram": "telegram", "टेलीग्राम": "telegram",
                "paint": "paint", "पेंट": "paint",
                "steam": "steam", "स्टीम": "steam",
                "settings": "settings", "सेटिंग्स": "settings",
                "task manager": "task manager", "टास्क मैनेजर": "task manager",
                "word": "word", "वर्ड": "word",
                "excel": "excel", "एक्सेल": "excel",
                "powerpoint": "powerpoint", "पावरपॉइंट": "powerpoint",
            }
            if app_name in app_aliases:
                app_name = app_aliases[app_name]
                return self._result("open_app", {"app_name": app_name},
                                    f"{app_name.title()} khol rahi hoon.", "neutral", agent)
        duration_words = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
            'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20,
            'thirty': 30, 'forty': 40, 'forty five': 45, 'sixty': 60,
            'एक': 1, 'दो': 2, 'तीन': 3, 'चार': 4, 'पांच': 5, 'पाँच': 5,
            'छह': 6, 'सात': 7, 'आठ': 8, 'नौ': 9, 'दस': 10,
            'पंद्रह': 15, 'बीस': 20, 'तीस': 30,
        }
        timer_command = re.sub(
            r"(?<!\w)(" + '|'.join(sorted(map(re.escape, duration_words), key=len, reverse=True)) +
            r")(?=\s+(?:seconds?|minutes?|hours?|सेकंड|मिनट|घंटे|घंटा)(?:\s|$))",
            lambda match: str(duration_words[match.group(1)]), command)
        timer_match = re.fullmatch(
            r"(?:set\s+(?:a\s+)?timer\s+for\s+)?"
            r"(\d+)\s*(seconds?|secs?|minutes?|mins?|hours?|सेकंड|सेकेंड|मिनट|घंटे|घंटा)"
            r"(?:\s+(?:ka|का))?"
            r"(?:\s+(?:timer|टाइमर)(?:\s+(?:lagao|laga do|set karo|लगाओ|लगा दो|सेट करो))?)?",
            timer_command,
        )
        if timer_match and any(word in command for word in ("timer", "टाइमर")):
            amount = int(timer_match.group(1))
            unit = timer_match.group(2)
            multiplier = 3600 if unit.startswith(("hour", "घंट")) else (
                60 if unit.startswith(("min", "मिनट")) else 1)
            if 0 < amount * multiplier <= 86400:
                return self._result("set_timer", {"seconds": amount * multiplier},
                                    "Timer laga rahi hoon.", "neutral", agent)
        words = v.split()
        # Markers cover BOTH romanized Hinglish AND Devanagari — STT now returns
        # Devanagari (e.g. "टाइम बताओ"), so roman-only markers would never match.
        if re.search(r"(?:^|\s)टाइम(?:\s|$)", command) or any(w in v for w in (
            "time kya", "time batao", "kitne baje", "kitna baj", "samay kya",
            "what time", "what's the time", "kya time",
            "समय", "कितने बजे", "कितना बज", "बजे है", "बजे हैं",
        )):
            return self._result("get_time", {}, "Abhi ka time dekhti hoon.", "neutral", agent)
        if any(w in v for w in (
            "aaj ki date", "aaj ki tarikh", "kaunsi tarikh", "what date",
            "what's the date", "date kya", "aaj kaunsa din", "konsa din",
            "तारीख", "तारिख", "आज की डेट", "आज कौन सा दिन", "कौन सा दिन", "डेट बता",
        )):
            return self._result("get_date", {}, "Date dekhti hoon.", "neutral", agent)
        if (("mausam" in v or "weather" in v or "मौसम" in v) and len(words) <= 5):
            return self._result("get_weather", {"city": DEFAULT_CITY}, "Mausam check karti hoon.", "think", agent)
        if "screenshot" in v or "screen shot" in v or "स्क्रीनशॉट" in v or "स्क्रीन शॉट" in v:
            return self._result("take_screenshot", {}, "Screenshot le rahi hoon.", "neutral", agent)

        # --- Volume (system) — deterministic, skip the LLM ---
        if any(w in v for w in ("volume mute", "mute kar", "awaaz band", "awaz band",
                                "आवाज़ बंद", "म्यूट", "mute karo")):
            return self._result("volume_mute", {}, "Mute kar diya.", "neutral", agent)
        if any(w in v for w in ("volume bada", "volume badha", "awaz bada", "awaaz bada",
                                "awaz badha", "sound bada", "volume up", "volume tez", "awaz tez",
                                "आवाज़ बढ़ा", "वॉल्यूम बढ़ा", "आवाज़ तेज़")):
            return self._result("volume_up", {"steps": 3}, "Volume badha rahi hoon.", "neutral", agent)
        if any(w in v for w in ("volume kam", "awaz kam", "awaaz kam", "sound kam",
                                "volume down", "volume ghata", "awaz dhimi",
                                "आवाज़ कम", "वॉल्यूम कम", "आवाज़ धीमी")):
            return self._result("volume_down", {"steps": 3}, "Volume kam kar rahi hoon.", "neutral", agent)

        # --- Lock screen ---
        if ("lock" in v or "लॉक" in v) and any(w in v for w in (
                "screen", "pc", "laptop", "computer", "स्क्रीन", "पीसी", "लैपटॉप")):
            return self._result("lock_screen", {}, "Screen lock kar rahi hoon.", "neutral", agent)

        # --- Open YouTube (plain, not "play X on youtube") ---
        if any(w in v for w in ("youtube", "यूट्यूब", "यूटुब", "यूटूब", "यू ट्यूब")) and any(w in v for w in ("open", "kholo", "khol", "खोल", "ओपन")) \
                and not any(w in v for w in ("play", "bajao", "lagao", "chala", "गाना", "बजा")):
            return self._result("open_youtube", {}, "YouTube khol rahi hoon.", "happy", agent)

        # --- Open a known app (deterministic — needs an open verb) ---
        _open_verb = any(w in v for w in (
            "kholo", "khol do", "khol de", "khol", "open", "launch", "chalu", "start",
            "खोल", "ओपन", "चालू", "शुरू"))
        if _open_verb:
            if "notepad" in v or "नोटपैड" in v:
                return self._result("open_notepad", {}, "Notepad khol rahi hoon.", "neutral", agent)
            if "calculator" in v or "calc" in v or "कैलकुलेटर" in v:
                return self._result("open_calculator", {}, "Calculator khol rahi hoon.", "neutral", agent)
            if "command prompt" in v or "terminal" in v or "cmd" in v or "टर्मिनल" in v:
                return self._result("open_terminal", {}, "Terminal khol rahi hoon.", "neutral", agent)
            if "vscode" in v or "vs code" in v or ("code" in v and "vs" in v) or "वीएस कोड" in v:
                return self._result("open_vscode", {}, "VS Code khol rahi hoon.", "neutral", agent)
            if "spotify" in v or "स्पॉटिफ" in v:
                return self._result("open_spotify", {}, "Spotify khol rahi hoon.", "happy", agent)
            if "file manager" in v or "file explorer" in v or "explorer" in v or "फाइल मैनेजर" in v:
                return self._result("open_file_manager", {}, "File manager khol rahi hoon.", "neutral", agent)

        # --- System info / vitals (deterministic queries) ---
        _wordset = set(re.findall(r'[a-z]+', v))
        if len(words) <= 6:
            if "battery" in v or "बैटरी" in v:
                return self._result("get_battery", {}, "Battery status dekh rahi hoon.", "neutral", agent)
            # "ram" collides with the greeting "Ram Ram" — gate it on a vitals cue.
            _ram_cue = any(w in v for w in ("usage", "memory", "kitni", "kitna", "free",
                                            "khali", "khaali", "percent", "%", "batao", "status",
                                            "कितनी", "कितना", "खाली"))
            if "memory" in _wordset or "रैम" in v or ("ram" in _wordset and _ram_cue):
                return self._result("get_ram_usage", {}, "RAM usage dekh rahi hoon.", "neutral", agent)
            if "storage" in v or "disk" in v or "स्टोरेज" in v:
                return self._result("get_storage", {}, "Storage dekh rahi hoon.", "neutral", agent)
            if "cpu" in _wordset or "processor" in v or "सीपीयू" in v:
                return self._result("get_cpu_usage", {}, "CPU usage dekh rahi hoon.", "neutral", agent)
            if "wifi" in v or "wi-fi" in v or "वाईफाई" in v or "वाई-फाई" in v:
                return self._result("get_wifi_status", {}, "WiFi status dekh rahi hoon.", "neutral", agent)

        # Hindi song names must be preserved as whole words, including matras.
        song_match = re.fullmatch(
            r"(?:स्पॉटिफाई\s+(?:पर|पे)\s+)?"
            r"(.+?)\s+(?:गाना|गीत|सॉन्ग)\s+(?:बजाओ|चलाओ|लगा दो)",
            command,
        )
        if song_match is None:
            song_match = re.fullmatch(
                r"(?:स्पॉटिफाई\s+(?:पर|पे)\s+)?(.+?)\s+प्ले\s+(?:करो|कर दो)",
                command,
            )
        if song_match and not re.search(
                r"(?:^|\s)(?:मत|नहीं|और|फिर)(?:\s|$)", command):
            return self._result(
                "spotify_play_song", {"query": song_match.group(1)},
                "Gaana laga rahi hoon.", "happy", agent)

        # --- Play a song/music (verb present → extract query locally) ---
        # Skip for Devanagari input: the local cleanup mangles Devanagari song
        # names (strips individual matra chars), so let the brain extract it.
        if re.search(r'[ऀ-ॿ]', v):
            return None
        _play_verbs = ("gana bajao", "gaana bajao", "song bajao", "music bajao", "gana laga",
                       "gaana laga", "gana chala", "gaana chala", "play karo", "play kar do",
                       "bajao", "laga do", "chala do", "गाना बजा", "गाना चला", "गाना लगा",
                       "बजाओ", "चला दो", "म्यूज़िक")
        if any(w in v for w in _play_verbs):
            query = re.sub(
                r"\b(play|karo|kar\s*do|bajao|baja|lagao|laga\s*do|chala\s*do|chalao|"
                r"gana|gaana|song|music|youtube|pe|par|mera|koi|ek|do|de|ka|ki|ke)\b",
                "", v, flags=re.I,
            )
            query = re.sub(r"[गानाबजाओचलालगादोम्यूज़िक\s]+", " ", query).strip(" .,-|")
            return self._result("spotify_play_song", {"query": query or "Hindi songs"},
                                "Gaana laga rahi hoon.", "happy", agent)

        return None

    def _offline(self, text: str, agent: str) -> Dict[str, Any]:
        """Useful local behavior when every remote model is unavailable."""
        value = text.lower().strip()
        if any(word in value for word in ("time", "kitna baj", "samay")):
            return self._result("get_time", {}, "Time check karti hoon.", "neutral", agent)
        if any(word in value for word in ("date", "tarikh", "aaj ki date")):
            return self._result("get_date", {}, "Aaj ki date dekhti hoon.", "neutral", agent)
        if "mausam" in value or "weather" in value:
            return self._result("get_weather", {"city": DEFAULT_CITY}, "Mausam check karti hoon.", "think", agent)
        if "screenshot" in value or "screen shot" in value:
            return self._result("take_screenshot", {}, "Screenshot le rahi hoon.", "neutral", agent)
        if any(word in value for word in ("gana", "song", "music", "spotify", "youtube")):
            query = re.sub(r"\b(play|bajao|lagao|gana|song|music|spotify|youtube|par)\b", "", value).strip()
            return self._result("spotify_play_song", {"query": query or "Hindi music"}, "Music laga rahi hoon.", "happy", agent)
        if "yaad rakh" in value or "remember" in value:
            return self._result("remember_user_info", {"info": text}, "Haan, yaad rakh liya.", "happy", "memory")
        return self._result("none", {}, "Haan bol, main sun rahi hoon.", "relaxed", "friend")

    @staticmethod
    def _result(action: str, params: Dict[str, Any], reply: str, emotion: str, agent: str) -> Dict[str, Any]:
        return {
            "action": action,
            "params": params,
            "reply": reply,
            "emotion": emotion,
            "agent": agent,
        }

    def _from_tool(self, name: str, args: Dict[str, Any], agent: str) -> Dict[str, Any]:
        if name == "chat_reply":
            return self._result(
                "none", {}, str(args.get("response_text", "Haan bol.")),
                str(args.get("emotion", "neutral")), agent,
            )

        action = str(args.get("action", "none"))
        if action not in self._actions:
            logger.warning("[Agent Hub] Rejected unknown action: %s", action)
            return self._result("none", {}, "Ye kaam abhi samajh nahi aaya, dobara bol.", "sad", agent)

        params = args.get("params", {})
        if not isinstance(params, dict):
            params = {}
        # Older prompts describe memory as key/value while the persistent
        # fact store accepts free-form text. Keep both formats compatible.
        if action == "remember_user_info" and "info" not in params:
            key = params.get("key", "")
            value = params.get("value", "")
            if key or value:
                params = {"info": f"{key}: {value}".strip(": ")}
        return self._result(
            action,
            params,
            str(args.get("spoken_reply", "Theek hai, kar rahi hoon.")),
            str(args.get("emotion", "neutral")),
            agent,
        )

    def _from_content(self, content: str, agent: str) -> Dict[str, Any]:
        """Normalize strict-JSON responses from models that do not use tools.

        Hardened so Shweta NEVER speaks raw JSON out loud: strips code fences, and
        when the JSON can't be parsed (most often because max_tokens truncated it
        mid-string), it still salvages just the 'reply' sentence — closed OR cut
        off — instead of reading the braces/keys aloud."""
        text = (content or "").strip()

        # Strip ```json ... ``` / ``` ... ``` fences some models wrap JSON in.
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
            text = re.sub(r"\s*```$", "", text).strip()

        parsed = None
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if match:
                try:
                    parsed = json.loads(match.group(0))
                except json.JSONDecodeError:
                    parsed = None

        if not isinstance(parsed, dict):
            # Un-parseable. If it LOOKS like JSON, pull out the reply text so we
            # speak the sentence, never the raw JSON. Otherwise speak it as-is.
            if "{" in text or '"reply"' in text or '"action"' in text:
                # 1) properly-closed "reply":"..." → JSON-unescape it
                m = re.search(r'"(?:reply|spoken_reply)"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
                if m:
                    try:
                        spoken = json.loads('"' + m.group(1) + '"')
                    except Exception:
                        spoken = m.group(1).replace('\\"', '"').replace('\\n', ' ')
                    return self._result("none", {}, spoken.strip() or "Haan bol.", "neutral", agent)
                # 2) truncated mid-reply (no closing quote) → salvage to end
                m2 = re.search(r'"(?:reply|spoken_reply)"\s*:\s*"(.*)$', text, flags=re.DOTALL)
                if m2:
                    spoken = m2.group(1).rstrip('"').replace('\\"', '"').replace('\\n', ' ').strip()
                    if spoken:
                        return self._result("none", {}, spoken, "neutral", agent)
                # 3) JSON-ish but nothing usable → safe generic, never raw braces
                return self._result("none", {}, "Haan bol, phir se bata.", "neutral", agent)
            return self._result("none", {}, text or "Haan bol.", "neutral", agent)

        if "action" not in parsed and "name" in parsed:
            parsed["action"] = parsed.get("name")
        return self._from_tool(
            "dispatch_action",
            {
                "action": parsed.get("action", "none"),
                "params": parsed.get("params", {}),
                "spoken_reply": parsed.get("reply", parsed.get("spoken_reply", "Haan bol.")),
                "emotion": parsed.get("emotion", "neutral"),
            },
            agent,
        )

    @staticmethod
    def _call_gemini_hub(api_key: str, model: str, system: str, history: list) -> str:
        try:
            from google import genai
            from google.genai import types
            # http timeout is in milliseconds; fail fast so the race can move on.
            client = genai.Client(
                api_key=api_key,
                # Gemini rejects deadlines under 10s, so clamp to the 10s minimum.
                http_options=types.HttpOptions(timeout=max(10000, int(LLM_TIMEOUT * 1000))),
            )
            msgs = []
            for m in history:
                role = "user" if m["role"] == "user" else "model"
                msgs.append({"role": role, "parts": [{"text": m["content"]}]})
            resp = client.models.generate_content(
                model=model,
                contents=msgs or [{"role": "user", "parts": [{"text": "hello"}]}],
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.7,
                    max_output_tokens=MAX_TOKENS,
                ),
            )
            return resp.text.strip()
        except Exception as exc:
            raise RuntimeError(f"Gemini hub failed: {exc}") from exc

    def think(self, user_input: str, language_manager=None) -> Dict[str, Any]:
        """Route one user message through a specialist agent and normalize its result."""
        text = (user_input or "").strip()
        if not text:
            return self._result("none", {}, "Kuch sunai nahi diya, phir se bol.", "sad", "friend")

        agent = self._select_agent(text)
        self.agent_stats[agent] = self.agent_stats.get(agent, 0) + 1
        self.conversation_history.append({"role": "user", "content": text})
        self.conversation_history = self.conversation_history[-8:]

        # FAST-PATH: trivial commands (time/date/weather/screenshot) answered
        # locally with ZERO LLM tokens — biggest credit + latency saver.
        fp = self._fast_path(text, agent)
        if fp is not None:
            self.conversation_history.append({"role": "assistant", "content": fp["reply"]})
            self.conversation_history = self.conversation_history[-8:]
            logger.info("[Agent Hub] fast-path (no LLM) → action=%s", fp["action"])
            return fp

        if not self._providers:
            response = self._offline(text, agent)
            self.conversation_history.append({"role": "assistant", "content": response["reply"]})
            return response

        system = (
            SYSTEM_PROMPT
            + "\n\n"
            + self._context(agent)
        )
        started = time.monotonic()

        # Skip providers that are cooling down (e.g. Gemini after a daily-quota
        # 429) so a dead provider never wastes a race slot.
        now = time.time()
        avail = [p for p in self._providers if self._cooldown.get(p[0], 0) <= now]
        # Honour cooldowns even when every provider is unavailable. Retrying
        # known quota failures on each utterance only adds network delay.

        # Split into a race group (free + fast → run in parallel, first valid
        # reply wins) and a sequential fallback (paid/slow providers, tried only
        # if the race group produced nothing).
        race = [p for p in avail if p[0] in RACE_PROVIDERS]
        fallback = [p for p in avail if p[0] not in RACE_PROVIDERS]

        result, who = self._race_providers(race, system, agent)
        if result is None:
            result, who = self._sequential_providers(
                fallback, system, agent, deadline=started + REPLY_TIMEOUT)

        if result is not None:
            self.conversation_history.append({"role": "assistant", "content": result["reply"]})
            self.conversation_history = self.conversation_history[-8:]
            logger.info("[Agent Hub] %s/%s completed in %.2fs", agent, who, time.monotonic() - started)
            return result

        logger.error("[Agent Hub] All providers failed")
        response = self._offline(text, agent)
        self.conversation_history.append({"role": "assistant", "content": response["reply"]})
        return response

    def _note_failure(self, name: str, exc: Exception) -> None:
        """On a quota/rate-limit failure, cool the provider down for an hour so
        it stops wasting a race slot the rest of the session."""
        s = str(exc).lower()
        if "429" in s or "resource_exhausted" in s or "quota" in s or "insufficient_quota" in s:
            self._cooldown[name] = time.time() + 3600
            logger.warning("[Agent Hub] %s quota-exhausted → cooling down 1h", name)

    def _call_one(self, provider, system: str, agent: str) -> Dict[str, Any]:
        """Call a single provider and normalize its reply. Raises on failure."""
        provider_name, client, model = provider
        if provider_name == "gemini_hub":
            content = self._call_gemini_hub(client, model, system, self.conversation_history)
            return self._from_content(content, agent)

        strict_messages = [{"role": "system", "content": system}] + self.conversation_history
        kwargs = dict(
            model=model,
            messages=strict_messages,
            temperature=0.7,
            max_tokens=MAX_TOKENS,
            timeout=LLM_TIMEOUT,
            response_format={"type": "json_object"},
        )
        try:
            response = client.chat.completions.create(**kwargs)
        except Exception as exc:
            # Some Groq models (gpt-oss-*) reject json_object with
            # "json_validate_failed". Retry once without it — _from_content
            # strips fences and salvages the JSON reliably.
            if "json_validate" in str(exc).lower() or "response_format" in str(exc).lower():
                kwargs.pop("response_format", None)
                response = client.chat.completions.create(**kwargs)
            else:
                raise
        message = response.choices[0].message
        if message.tool_calls:
            call = message.tool_calls[0]
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            return self._from_tool(call.function.name, args, agent)
        return self._from_content(message.content or "", agent)

    def _race_providers(self, providers, system: str, agent: str):
        """Run the given providers in parallel; return (result, name) from the
        first one that answers, or (None, '') if all fail/time out."""
        if not providers:
            return None, ""
        if len(providers) == 1:
            return self._sequential_providers(providers, system, agent)
        # NOTE: do NOT use `with ThreadPoolExecutor(...)` — its __exit__ waits for
        # every submitted future, so a slow loser would block us even after the
        # winner replied. Shut down with wait=False so stragglers finish in the
        # background and we return the instant the first valid reply lands.
        pool = concurrent.futures.ThreadPoolExecutor(max_workers=len(providers))
        futures = {pool.submit(self._call_one, p, system, agent): p[0] for p in providers}
        result, who = None, ""
        try:
            for fut in concurrent.futures.as_completed(futures, timeout=LLM_TIMEOUT + 2):
                name = futures[fut]
                try:
                    result, who = fut.result(), name
                    break
                except Exception as exc:
                    logger.warning("[Agent Hub] %s failed: %s", name, exc)
                    self._note_failure(name, exc)
        except concurrent.futures.TimeoutError:
            logger.warning("[Agent Hub] race timed out")
        pool.shutdown(wait=False, cancel_futures=True)
        return result, who

    def _sequential_providers(self, providers, system: str, agent: str, deadline=None):
        """Try providers one by one; return (result, name) from the first that
        answers, or (None, '')."""
        if deadline is None:
            deadline = time.monotonic() + LLM_TIMEOUT
        for provider in providers:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            name = provider[0]
            pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            future = pool.submit(self._call_one, provider, system, agent)
            try:
                return future.result(timeout=remaining), name
            except concurrent.futures.TimeoutError:
                logger.warning("[Agent Hub] reply deadline reached")
                break
            except Exception as exc:
                if "503" in str(exc):
                    logger.warning("[Agent Hub] %s overloaded (503), skipping", name)
                else:
                    logger.warning("[Agent Hub] %s failed: %s", name, exc)
                self._note_failure(name, exc)
            finally:
                pool.shutdown(wait=False, cancel_futures=True)
        return None, ""
