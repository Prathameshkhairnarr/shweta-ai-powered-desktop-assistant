"""Security regressions; all external effects are mocked."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from assistant.channels.telegram_bot import ShwetaTelegramBot
from assistant.skills import apps, system


class SecurityFixTests(unittest.TestCase):
    def _bot(self, user_id=111):
        bot = ShwetaTelegramBot.__new__(ShwetaTelegramBot)
        bot.allowed_id = user_id
        bot.pending_files = {}
        bot.pending_actions = {}
        bot._command_count = 0
        bot.bolna = Mock()
        bot.desktop_action = Mock(return_value={"status": "success", "message": "mocked"})
        return bot

    def test_unauthorized_start_and_message_cannot_take_over(self):
        bot = self._bot()
        for handler, text in ((bot.start_handler, "/start"),
                              (bot.message_handler, "hello")):
            msg = SimpleNamespace(text=text, reply_text=AsyncMock())
            update = SimpleNamespace(effective_user=SimpleNamespace(id=222), message=msg)
            asyncio.run(handler(update, None))
            self.assertEqual(bot.allowed_id, 111)
            bot.desktop_action.assert_not_called()

    def test_telegram_blocks_all_registered_high_risk_actions(self):
        bot = self._bot()
        for action in ("clear_notes", "delete_file", "send_email", "send_whatsapp"):
            bot.ai_brain = lambda _text, action=action: {
                "action": action, "params": {}, "reply": "ok"}
            msg = SimpleNamespace(text="test", reply_text=AsyncMock())
            update = SimpleNamespace(effective_user=SimpleNamespace(id=111), message=msg)
            asyncio.run(bot.message_handler(update, None))
            self.assertEqual(bot.pending_actions[111]["action"], action)
        bot.desktop_action.assert_not_called()

    def test_high_risk_action_needs_same_user_and_fresh_confirmation(self):
        bot = self._bot()
        bot.pending_actions[111] = {"action": "clear_notes", "params": {},
                                    "timestamp": __import__('time').time(), "request_id": "a" * 16}
        reply = AsyncMock()
        query = SimpleNamespace(answer=AsyncMock(), message=SimpleNamespace(reply_text=reply),
                                data="confirm_action_" + "a" * 16)
        unauthorized = SimpleNamespace(effective_user=SimpleNamespace(id=222), callback_query=query)
        asyncio.run(bot.confirm_action_handler(unauthorized, None))
        bot.desktop_action.assert_not_called()
        self.assertIn(111, bot.pending_actions)
        authorized = SimpleNamespace(effective_user=SimpleNamespace(id=111), callback_query=query)
        query.data = "confirm_action_" + "b" * 16
        asyncio.run(bot.confirm_action_handler(authorized, None))
        bot.desktop_action.assert_not_called()
        query.data = "confirm_action_" + "a" * 16
        asyncio.run(bot.confirm_action_handler(authorized, None))
        bot.desktop_action.assert_called_once_with("clear_notes", {})
        self.assertNotIn(111, bot.pending_actions)

    def test_safe_command_never_sends_input_to_shell(self):
        with patch.object(system.subprocess, "run") as run:
            result = system.run_command("echo FIRST & echo SECOND")
            self.assertEqual(result["status"], "success")
            run.assert_not_called()
            self.assertEqual(system.run_command("ipconfig & whoami")["status"], "error")
            system.run_command("ipconfig")
            self.assertFalse(run.call_args.kwargs["shell"])

    def test_unknown_app_name_cannot_reach_shell(self):
        with patch.object(apps.subprocess, "Popen") as launch:
            result = apps.open_app('auditapp" & echo BAD & rem "')
            self.assertEqual(result["status"], "error")
            launch.assert_not_called()

    def test_close_app_fallback_does_not_use_shell(self):
        with patch.object(apps.subprocess, "run", return_value=SimpleNamespace(returncode=1)) as run:
            apps.close_app('audit" & echo BAD & rem "')
            self.assertEqual(run.call_count, 2)
            self.assertFalse(run.call_args.kwargs["shell"])
            self.assertIsInstance(run.call_args.args[0], list)

    def test_vscode_uses_executable_instead_of_cmd_shim(self):
        with patch.object(apps.os.path, "isfile", return_value=True), \
                patch.object(apps.subprocess, "Popen") as launch:
            self.assertEqual(apps.open_vscode()["status"], "success")
            self.assertTrue(launch.call_args.args[0][0].endswith("Code.exe"))
            self.assertFalse(launch.call_args.kwargs["shell"])

    def test_upload_rejects_path_escape(self):
        bot = self._bot()
        async def check(name):
            file = SimpleNamespace(download_to_drive=AsyncMock())
            document = SimpleNamespace(file_id="mock", file_name=name)
            msg = SimpleNamespace(document=document, photo=None, video=None, audio=None,
                                  reply_text=AsyncMock())
            update = SimpleNamespace(effective_user=SimpleNamespace(id=111), message=msg)
            context = SimpleNamespace(bot=SimpleNamespace(get_file=AsyncMock(return_value=file)))
            await bot.file_upload_handler(update, context)
            file.download_to_drive.assert_not_awaited()
        for name in ("../outside.txt", "C:\\outside.txt", "folder/file.txt"):
            asyncio.run(check(name))


if __name__ == "__main__":
    unittest.main()
