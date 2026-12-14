"""Regression checks for local routing and bounded provider waits.

Run with python -m unittest command_latency_tests. No desktop actions are run.
"""
import threading
import time
import unittest
from unittest.mock import patch
from unittest.mock import Mock
from types import SimpleNamespace

from assistant.agent_system import MultiAgentBrain
from agent.llm import LLMClient, LLMResponse
from agent.orchestrator import AgentOrchestrator
from assistant.skills import spotify
from assistant.skills import browser
from assistant.skills import weather


class CommandLatencyTests(unittest.TestCase):
    def setUp(self):
        self.brain = MultiAgentBrain.__new__(MultiAgentBrain)
        self.brain._cooldown = {}

    def test_common_commands_route_locally(self):
        cases = {
            "shweta open youtube": "open_youtube",
            "श्वेता यूट्यूब खोलो": "open_youtube",
            "यू ट्यूब ओपन करो": "open_youtube",
            "खवटाओ ओपन यूटूब": "open_youtube",
            "कैलकुलेटर ओपन करो": "open_calculator",
            "नोटपैड खोलो": "open_notepad",
            "श्वेता गूगल खोलो": "open_google",
            "open new tab": "browser_new_tab",
            "पेज रिफ्रेश करो": "browser_refresh",
            "बैटरी कितनी है": "get_battery",
            "टाइम बताओ": "get_time",
            "volume down": "volume_down",
            "क्रोम खोलो": "open_app",
            "open brave": "open_app",
            "मेरे नोट्स दिखाओ": "list_notes",
            "टाइमर दिखाओ": "list_timers",
            "system info": "get_system_info",
            "ताइम क्यो है?": "get_time",
            "वे दर बताओ?": "get_weather",
            "यूट्यूब बंद करो": "close_youtube",
        }
        for phrase, action in cases.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(self.brain._fast_path(phrase, "desktop")["action"], action)

    def test_parameters_preserve_units_and_hindi_song_names(self):
        for phrase, seconds in {
            "set a timer for 5 minutes": 300,
            "५ मिनट का टाइमर लगाओ": 300,
            "2 hours timer": 7200,
        }.items():
            with self.subTest(phrase=phrase):
                result = self.brain._fast_path(phrase, "desktop")
                self.assertEqual(result["action"], "set_timer")
                self.assertEqual(result["params"]["seconds"], seconds)
        result = self.brain._fast_path("तुम ही हो गाना चलाओ", "desktop")
        self.assertEqual(result["params"]["query"], "तुम ही हो")
        result = self.brain._fast_path("अक्षर इस दुनिया में प्ले करो।", "desktop")
        self.assertEqual(result["action"], "spotify_play_song")
        self.assertEqual(result["params"]["query"], "अक्षर इस दुनिया में")

    def test_ambiguous_or_negative_commands_are_not_shortcuts(self):
        for phrase in (
            "केसरीया गाना मत बजाओ",
            "पहले केसरीया गाना बजाओ और फिर टाइमर लगाओ",
            "do not open google", "explain how to open new tab",
            "0 minute ka timer lagao",
            "do not open chrome", "explain how to open brave",
        ):
            with self.subTest(phrase=phrase):
                self.assertIsNone(self.brain._fast_path(phrase, "desktop"))

    def test_provider_deadline_does_not_wait_for_late_worker(self):
        release = threading.Event()
        self.brain._call_one = lambda *args: release.wait(2)
        started = time.monotonic()
        try:
            result = self.brain._sequential_providers(
                [("slow",)], "", "desktop", deadline=started + 0.05)
            self.assertEqual(result, (None, ""))
            self.assertLess(time.monotonic() - started, 0.5)
        finally:
            release.set()

    def test_agent_rate_limit_falls_back_without_sleep_or_retry(self):
        client = LLMClient.__new__(LLMClient)
        client._providers = [("limited", None, ""), ("healthy", None, "")]
        calls = []

        def respond(name, *args):
            calls.append(name)
            if name == "limited":
                raise RuntimeError("429 try again in 15 seconds")
            return LLMResponse(content="ok")

        client._call_provider = respond
        with patch("agent.llm.time.sleep", side_effect=AssertionError("Blocking retry")):
            result = client.chat([{"role": "user", "content": "test"}])
        self.assertEqual(calls, ["limited", "healthy"])
        self.assertEqual(result.content, "ok")
        self.assertEqual(result.provider, "healthy")

    def test_single_action_fallback_runs_in_background_and_forwards_events(self):
        orchestrator = AgentOrchestrator.__new__(AgentOrchestrator)
        orchestrator._loop = Mock()
        orchestrator._event_cb = Mock()
        task = SimpleNamespace(task_id="latency-test", max_steps=20)
        with patch("agent.orchestrator.task_manager.create", return_value=task):
            result = orchestrator._start_agent_task("example task", intent="single_action")
        orchestrator._loop.run.assert_called_once_with(task)
        orchestrator._loop.run_sync.assert_not_called()
        self.assertEqual(task.max_steps, 5)
        self.assertEqual(result["task_id"], task.task_id)
        self.assertEqual(result["action"], "agent_task")
        event = SimpleNamespace(task_id=task.task_id)
        orchestrator._on_loop_event(event)
        orchestrator._event_cb.assert_called_once_with(event)

    def test_spotify_device_lookup_stops_when_time_budget_expires(self):
        class NoDevice(Exception):
            http_status = 404

        client = Mock()
        client.search.return_value = {"tracks": {"items": [{
            "name": "Test", "artists": [{"name": "Artist"}], "uri": "spotify:track:test"
        }]}}
        client.start_playback.side_effect = NoDevice()
        client.devices.return_value = {"devices": []}
        with patch.object(spotify, "_init_spotipy", return_value=True), \
                patch.object(spotify, "_sp_client", client), \
                patch.object(spotify, "_ensure_spotify_open"), \
                patch.object(spotify, "spotify_auto_play", return_value={"status": "fallback"}) as fallback, \
                patch.object(spotify.time, "monotonic", side_effect=[0, 0, 9, 9]), \
                patch.object(spotify.time, "sleep"):
            self.assertEqual(spotify.spotify_play_song("test")["status"], "fallback")
        client.devices.assert_called_once()
        fallback.assert_called_once_with("test")

    def test_close_youtube_requires_unique_target_and_verified_focus(self):
        target = Mock(title="YouTube - Brave", isMinimized=False)
        other = Mock(title="Mail - Brave", isMinimized=False)
        for windows, active, should_close in (
            ([], other, False),
            ([target, Mock(title="YouTube - Chrome")], target, False),
            ([target], other, False),
            ([target], target, True),
        ):
            with self.subTest(should_close=should_close, count=len(windows)), \
                    patch("pygetwindow.getAllWindows", return_value=windows), \
                    patch("pygetwindow.getActiveWindow", return_value=active), \
                    patch.object(browser.pyautogui, "hotkey") as hotkey:
                result = browser.close_youtube()
                self.assertEqual(result["status"], "success" if should_close else "error")
                if should_close:
                    hotkey.assert_called_once_with("ctrl", "w")
                else:
                    hotkey.assert_not_called()

    def test_spotify_reuses_inactive_desktop_without_relaunch(self):
        class NoActiveDevice(Exception):
            http_status = 404

        client = Mock()
        client.search.return_value = {"tracks": {"items": [{
            "name": "Test", "artists": [{"name": "Artist"}], "uri": "spotify:track:test"
        }]}}
        client.start_playback.side_effect = [NoActiveDevice(), None]
        client.devices.return_value = {"devices": [{
            "id": "desktop", "type": "Computer", "is_restricted": False, "is_active": False
        }]}
        with patch.object(spotify, "_init_spotipy", return_value=True), \
                patch.object(spotify, "_sp_client", client), \
                patch.object(spotify, "_ensure_spotify_open") as launch, \
                patch.object(spotify, "spotify_auto_play") as fallback, \
                patch.object(spotify.time, "sleep") as sleep:
            result = spotify.spotify_play_song("test")
        self.assertEqual(result["status"], "success")
        client.start_playback.assert_called_with(device_id="desktop", uris=["spotify:track:test"])
        launch.assert_not_called()
        sleep.assert_not_called()
        fallback.assert_not_called()

    def test_weather_cache_expires_and_returns_independent_results(self):
        response = Mock()
        response.json.return_value = {"current": {"temperature_2m": 25, "weather_code": 0}}
        with patch.object(weather, "_weather_cache", {}), \
                patch.object(weather.requests, "get", return_value=response) as get:
            with patch.object(weather.time, "monotonic", return_value=100):
                first = weather.get_weather("Pune")
                first["message"] = "changed"
                second = weather.get_weather(" pune ")
                self.assertNotEqual(second["message"], "changed")
                self.assertEqual(get.call_count, 1)
            with patch.object(weather.time, "monotonic", return_value=161):
                weather.get_weather("Pune")
                self.assertEqual(get.call_count, 2)

    def test_literal_payloads_route_before_task_controls(self):
        brain = MultiAgentBrain.__new__(MultiAgentBrain)
        brain._cooldown = {}
        brain._providers = []
        brain.agent_stats = {}
        brain.conversation_history = []
        orchestrator = AgentOrchestrator.__new__(AgentOrchestrator)
        orchestrator._brain = brain
        for phrase, action, params in (
            ("type karo cancel", "type_text", {"text": "cancel"}),
            ("note karo pause and resume", "add_note", {"text": "pause and resume"}),
            ("remind me in 5 minutes to Drink water", "set_reminder",
             {"minutes": 5, "message": "Drink water"}),
            ("१० मिनट बाद पानी पीना याद दिलाओ", "set_reminder",
             {"minutes": 10, "message": "पानी पीना"}),
        ):
            with self.subTest(phrase=phrase):
                result = orchestrator.process(phrase)
                self.assertEqual(result["action"], action)
                self.assertEqual(result["params"], params)


if __name__ == "__main__":
    unittest.main()

