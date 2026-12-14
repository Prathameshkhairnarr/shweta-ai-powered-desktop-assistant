"""
Standalone test preview for Shweeta Screen Dock Mode.
Run this directly to test the Dynamic Island floating dock in isolation!
"""

import sys
from pathlib import Path
from PyQt5.QtWidgets import QApplication

# Setup path
ROOT_DIR = Path(__file__).parent
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "assistant" / "ui"))

from dock_window import DockWindow


def main():
    app = QApplication(sys.argv)

    def on_mic():
        print("[Preview] Mic clicked!")
        win.set_state(DockWindow.STATE_LISTENING)

    def on_action(act):
        print(f"[Preview] Quick action triggered: {act}")
        win.add_notification("info", f"Action: {act}", "Quick action was executed.")

    def on_chat(msg):
        print(f"[Preview] User chat: {msg}")
        win.set_text(f"Echo: {msg}")

    def on_decision(dec, fname):
        print(f"[Preview] Decision {dec} on {fname}")

    win = DockWindow(
        on_mic_click=on_mic,
        on_quick_action=on_action,
        on_chat_submit=on_chat,
        on_change_decision=on_decision
    )

    # Populate with sample developer data
    def setup_sample_data():
        win.add_code_change(
            "assistant/skills/system.py",
            ["+ def get_gpu_status():", "+     return 'RTX 4090 @ 45C'"],
            ["- def old_gpu_check():", "-     pass"]
        )
        win.add_code_change(
            "config.py",
            ["+ DOCK_MODE_ENABLED = True"],
            []
        )
        win.add_notification("success", "Build Succeeded", "All 42 tests passed without errors.")
        win.add_notification("info", "Git Push", "Branch 'feature/dock' pushed to origin.")
        win.set_ai_status("Optimizing prompt weights...", 65)

    from PyQt5.QtCore import QTimer
    QTimer.singleShot(1000, setup_sample_data)

    win.show()
    win.raise_()
    win.activateWindow()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()

