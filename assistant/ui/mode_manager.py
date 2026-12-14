"""
Shweta UI Mode Manager — Orchestrates VRM Mode and Screen Dock Mode.

Allows switching between:
  - VRM Mode (3D interactive anime avatar)
  - Screen Dock Mode (Apple Dynamic Island style black pill cockpit)

Hotkeys:
  - Alt+Shift+D: Switch to Dock Mode
  - Alt+Shift+V: Switch to VRM Mode
"""

import logging
from typing import Callable, Optional, Dict, Any, List
from PyQt5.QtWidgets import QApplication

from avatar_window import AvatarWindow
from dock_window import DockWindow

logger = logging.getLogger(__name__)


class UIModeManager:
    """Coordinates and multiplexes between AvatarWindow and DockWindow."""

    MODE_VRM = "vrm"
    MODE_DOCK = "dock"

    STATE_IDLE = "idle"
    STATE_LISTENING = "listening"
    STATE_THINKING = "thinking"
    STATE_SPEAKING = "speaking"

    def __init__(
        self,
        on_mic_click: Optional[Callable] = None,
        on_quick_action: Optional[Callable] = None,
        on_chat_submit: Optional[Callable[[str], None]] = None,
        on_change_decision: Optional[Callable[[str, str], None]] = None,
        on_close: Optional[Callable] = None,
        initial_mode: str = "vrm"
    ):
        self.current_mode = initial_mode
        self._on_close = on_close
        self._on_mic_click = on_mic_click
        self._on_quick_action = on_quick_action
        self._on_chat_submit = on_chat_submit
        self._on_change_decision = on_change_decision

        # 1. Initialize VRM Avatar Window (kept completely untouched)
        self.vrm_window = AvatarWindow(
            on_mic_click=on_mic_click,
            on_quick_action=on_quick_action,
            on_close=on_close
        )

        # 2. Initialize Dock Window (Dynamic Island mode)
        self.dock_window = DockWindow(
            on_mic_click=on_mic_click,
            on_quick_action=on_quick_action,
            on_chat_submit=on_chat_submit,
            on_change_decision=on_change_decision,
            on_mode_switch=self.switch_mode,
            on_close=on_close
        )

        # Apply initial visibility
        if self.current_mode == self.MODE_VRM:
            self.dock_window.hide()
            self.vrm_window.show()
        else:
            self.vrm_window.hide()
            self.dock_window.show()

    @property
    def active_window(self):
        """Returns currently active window."""
        return self.dock_window if self.current_mode == self.MODE_DOCK else self.vrm_window

    def switch_mode(self, mode: str) -> None:
        """Switch between VRM and Dock modes seamlessly."""
        if mode == self.current_mode:
            return

        logger.info(f"[ModeManager] Switching mode: {self.current_mode} -> {mode}")
        if mode == self.MODE_DOCK:
            self.vrm_window.hide()
            self.dock_window.show()
            self.dock_window.activateWindow()
            self.current_mode = self.MODE_DOCK
            self.dock_window.add_notification("info", "Dock Mode Active", "Switched to Dynamic Island cockpit")
        else:
            self.dock_window.hide()
            self.vrm_window.show()
            self.vrm_window.activateWindow()
            self.current_mode = self.MODE_VRM

    # ========== COMPATIBILITY WRAPPERS FOR MAIN.PY ==========

    def set_state(self, state: str) -> None:
        self.vrm_window.set_state(state)
        self.dock_window.set_state(state)

    def set_text(self, text: str) -> None:
        self.vrm_window.set_text(text)
        self.dock_window.set_text(text)

    def set_mic_enabled(self, enabled: bool) -> None:
        self.vrm_window.set_mic_enabled(enabled)
        self.dock_window.set_mic_enabled(enabled)

    def schedule(self, func: Callable, *args) -> None:
        # Schedule on the active Qt event loop
        self.vrm_window.schedule(func, *args)

    def run(self) -> None:
        """Run the Qt event loop."""
        if self.current_mode == self.MODE_VRM:
            self.vrm_window.run()
        else:
            self.dock_window.run()

    def set_lip_sync(self, volume: float) -> None:
        self.vrm_window.set_lip_sync(volume)
        self.dock_window.set_lip_sync(volume)

    def set_emotion(self, emotion: str, intensity: float = 0.8) -> None:
        self.vrm_window.set_emotion(emotion, intensity)
        self.dock_window.set_emotion(emotion, intensity)

    def change_style(self, style_type: str) -> None:
        self.vrm_window.change_style(style_type)

    def trigger_micro_expression(self, *args, **kwargs) -> None:
        self.vrm_window.trigger_micro_expression(*args, **kwargs)

    def trigger_idle_animation(self, *args, **kwargs) -> None:
        self.vrm_window.trigger_idle_animation(*args, **kwargs)

    def show_chat_bubble(self, text: str, duration: float = 5.0) -> None:
        self.vrm_window.show_chat_bubble(text, duration)
        self.dock_window.set_text(text)

    def show_typing_bubble(self) -> None:
        self.vrm_window.show_typing_bubble()
        self.dock_window.show_typing_bubble()

    def hide_chat_bubble(self) -> None:
        self.vrm_window.hide_chat_bubble()
        self.dock_window.hide_chat_bubble()

    def set_speak_reaction_fn(self, fn: Callable) -> None:
        self.vrm_window.set_speak_reaction_fn(fn)

    def _close(self) -> None:
        self.vrm_window._close()
        self.dock_window._close()

    # ========== DOCK-SPECIFIC PASS-THROUGHS ==========

    def add_code_change(self, filename: str, additions: List[str], removals: List[str]) -> None:
        self.dock_window.add_code_change(filename, additions, removals)

    def add_notification(self, notif_type: str, title: str, desc: str) -> None:
        self.dock_window.add_notification(notif_type, title, desc)

    def set_ai_status(self, text: str, progress: int) -> None:
        self.dock_window.set_ai_status(text, progress)

