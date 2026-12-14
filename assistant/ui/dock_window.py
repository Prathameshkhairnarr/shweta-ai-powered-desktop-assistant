"""
Shweta Screen Dock Window — PyQt5 + QWebEngineView + Local HTTP Server.
Apple Dynamic Island Style Floating Dock for Developers.

Provides compatible API with AvatarWindow:
  - set_state(state)
  - set_text(text)
  - set_mic_enabled(enabled)
  - schedule(func, *args)
  - run()
Plus Dock-specific developer cockpit methods:
  - add_code_change(filename, additions, removals)
  - add_notification(type, title, desc)
  - set_ai_status(text, progress)
  - set_dock_state(state)
  - update_stats(cpu, ram, git, errors)
"""

import http.server
import logging
import os
import sys
import threading
import time
from functools import partial
from pathlib import Path
from typing import Callable, Optional, Dict, Any, List

from PyQt5.QtWidgets import (
    QMainWindow, QApplication, QWidget, QSystemTrayIcon, QMenu, QAction
)
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineSettings, QWebEnginePage
from PyQt5.QtCore import QUrl, Qt, QTimer, QPoint, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPixmap, QPainter, QBrush

logger = logging.getLogger(__name__)

DOCK_DIR = Path(__file__).parent / "dock"
DOCK_HTTP_PORT = 8766


def _start_dock_server():
    """Start local HTTP server to serve dock HTML/SVG assets."""
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(DOCK_DIR))
    try:
        server = http.server.HTTPServer(("127.0.0.1", DOCK_HTTP_PORT), handler)
        server.serve_forever()
    except Exception as e:
        logger.warning(f"[Dock Server] Server thread note: {e}")


class CustomDockWebPage(QWebEnginePage):
    """Page subclass redirecting JS console to Python logs."""
    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        logger.debug(f"[Dock JS] Line {lineNumber}: {message}")


class DockWindow(QMainWindow):
    """
    Apple Dynamic Island style Screen Dock for Shweta AI Assistant.
    Frameless, transparent, always-on-top developer cockpit.
    """

    STATE_IDLE = "idle"
    STATE_LISTENING = "listening"
    STATE_THINKING = "thinking"
    STATE_SPEAKING = "speaking"

    _schedule_signal = pyqtSignal(object, tuple)

    def __init__(
        self,
        on_mic_click: Optional[Callable] = None,
        on_quick_action: Optional[Callable] = None,
        on_chat_submit: Optional[Callable[[str], None]] = None,
        on_change_decision: Optional[Callable[[str, str], None]] = None,
        on_mode_switch: Optional[Callable[[str], None]] = None,
        on_close: Optional[Callable] = None
    ) -> None:
        self._app = QApplication.instance()
        if self._app is None:
            self._app = QApplication(sys.argv)

        super().__init__()

        self.on_mic_click = on_mic_click
        self._on_quick_action = on_quick_action
        self._on_chat_submit = on_chat_submit
        self._on_change_decision = on_change_decision
        self._on_mode_switch = on_mode_switch
        self._on_close = on_close
        self._is_closing = False
        self.state = self.STATE_IDLE
        self._mic_enabled = True

        self._schedule_signal.connect(self._execute_scheduled)

        # Start server for dock assets
        self._server_thread = threading.Thread(target=_start_dock_server, daemon=True)
        self._server_thread.start()

        # Frameless, Always-On-Top, Transparent window
        self.setWindowTitle("Shweeta Dock")
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        # Position at exact top-center of screen (anchored to top bezel)
        screen = QApplication.primaryScreen().geometry()
        # Bounds large enough for full 720x540 developer cockpit
        self.dock_w = 780
        self.dock_h = 580
        self.resize(self.dock_w, self.dock_h)
        init_x = int((screen.width() - self.dock_w) / 2)
        init_y = 0
        self.move(init_x, init_y)

        # WebEngine setup
        central = QWidget(self)
        self.setCentralWidget(central)
        central.setStyleSheet("background: transparent;")

        self.web = QWebEngineView(central)
        self.web.setAttribute(Qt.WA_TranslucentBackground)
        self.web.setPage(CustomDockWebPage(self.web))
        self.web.setGeometry(0, 0, self.dock_w, self.dock_h)

        settings = self.web.settings()
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)
        self.web.page().setBackgroundColor(Qt.transparent)

        # Title change IPC from JS
        self.web.page().titleChanged.connect(self._on_title_change)

        # System tray
        self._setup_tray()

        # Load Dock UI
        QTimer.singleShot(400, self._load_dock)

        # Background stats monitor (CPU, RAM, Git)
        self._stats_timer = QTimer(self)
        self._stats_timer.timeout.connect(self._poll_system_stats)
        self._stats_timer.start(3000)

    def _setup_tray(self):
        """Setup dock tray icon."""
        pixmap = QPixmap(32, 32)
        pixmap.fill(QColor(0, 0, 0, 0))
        painter = QPainter(pixmap)
        painter.setBrush(QBrush(QColor(168, 85, 247)))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(4, 10, 24, 12, 6, 6)
        painter.end()

        self._tray_icon = QSystemTrayIcon(QIcon(pixmap), self)
        self._tray_icon.setToolTip("Shweeta Dynamic Dock")

        menu = QMenu()
        show_action = QAction("Show Dock", self)
        show_action.triggered.connect(self.show)
        hide_action = QAction("Hide Dock", self)
        hide_action.triggered.connect(self.hide)
        switch_vrm = QAction("Switch to VRM Avatar", self)
        switch_vrm.triggered.connect(lambda: self._on_mode_switch("vrm") if self._on_mode_switch else None)
        quit_action = QAction("Quit Shweeta", self)
        quit_action.triggered.connect(self._close)

        menu.addAction(show_action)
        menu.addAction(hide_action)
        menu.addSeparator()
        menu.addAction(switch_vrm)
        menu.addSeparator()
        menu.addAction(quit_action)

        self._tray_icon.setContextMenu(menu)
        self._tray_icon.show()

    def _load_dock(self):
        """Load dock.html directly from file or HTTP server."""
        dock_file = DOCK_DIR / "dock.html"
        self.web.setUrl(QUrl.fromLocalFile(str(dock_file.resolve())))

    # ========== PUBLIC COMPATIBILITY API ==========

    def set_state(self, state: str) -> None:
        """Set dock state: idle, listening, thinking, speaking."""
        self.state = state
        self._run_js(f"if(window.setDockStatus) window.setDockStatus('{state}')")
        if state == self.STATE_IDLE:
            self.set_waveform(0.0)

    def set_text(self, text: str) -> None:
        """Set text / message."""
        escaped = text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")
        self._run_js(f"if(window.addChatMessage) window.addChatMessage('{escaped}', 'ai')")

    def set_mic_enabled(self, enabled: bool) -> None:
        self._mic_enabled = enabled

    def set_lip_sync(self, volume: float) -> None:
        """Pass audio volume to animated waveform bars."""
        self.set_waveform(volume)

    def set_emotion(self, emotion: str, intensity: float = 0.8) -> None:
        """Map emotions to dynamic ambient glow colors."""
        glow_map = {
            "happy": "rgba(255, 215, 0, 0.4)",
            "angry": "rgba(255, 68, 68, 0.5)",
            "sad": "rgba(79, 172, 254, 0.4)",
            "surprised": "rgba(168, 85, 247, 0.5)",
            "relaxed": "rgba(0, 255, 136, 0.4)",
            "neutral": "rgba(108, 92, 231, 0.3)"
        }
        color = glow_map.get(emotion.lower(), "rgba(108, 92, 231, 0.3)")
        self._run_js(f"if(window.setGlow) window.setGlow('{color}', false)")

    def change_style(self, style_type: str) -> None:
        pass

    def trigger_micro_expression(self, *args, **kwargs) -> None:
        pass

    def trigger_idle_animation(self, *args, **kwargs) -> None:
        pass

    def show_chat_bubble(self, text: str, duration: float = 5.0) -> None:
        self.set_text(text)

    def show_typing_bubble(self) -> None:
        self._run_js("if(window.showTyping) window.showTyping(true)")

    def hide_chat_bubble(self) -> None:
        self._run_js("if(window.showTyping) window.showTyping(false)")

    def schedule(self, func: Callable, *args) -> None:
        if self._is_closing:
            return
        try:
            self._schedule_signal.emit(func, args)
        except RuntimeError:
            pass

    def run(self) -> None:
        self.show()
        self._app.exec_()

    # ========== DOCK SPECIFIC API ==========

    def set_waveform(self, volume: float) -> None:
        """Update waveform visualization."""
        vol = max(0.0, min(1.0, volume))
        self._run_js(f"if(window.setWaveform) window.setWaveform({vol:.3f})")

    def add_code_change(self, filename: str, additions: List[str], removals: List[str]) -> None:
        """Inject code diff review into the dock."""
        import json
        fname_esc = filename.replace("'", "\\'")
        add_json = json.dumps(additions)
        rem_json = json.dumps(removals)
        self._run_js(f"if(window.addCodeChange) window.addCodeChange('{fname_esc}', {add_json}, {rem_json})")

    def add_notification(self, notif_type: str, title: str, desc: str) -> None:
        """Show stacked smart alert in dock."""
        t_esc = title.replace("'", "\\'")
        d_esc = desc.replace("'", "\\'")
        self._run_js(f"if(window.addNotification) window.addNotification('{notif_type}', '{t_esc}', '{d_esc}')")

    def set_ai_status(self, text: str, progress: int) -> None:
        """Display AI thinking progress bar."""
        txt_esc = text.replace("'", "\\'")
        self._run_js(f"if(window.setAIStatus) window.setAIStatus('{txt_esc}', {progress})")

    # ========== SYSTEM STATS & GIT ==========

    def _poll_system_stats(self):
        """Fetch CPU, RAM and Git status."""
        try:
            import psutil
            cpu = int(psutil.cpu_percent(interval=None))
            ram = f"{psutil.virtual_memory().percent:.0f}%"
        except Exception:
            cpu = 15
            ram = "45%"

        git_branch = self._get_git_branch()
        errors = 0
        self._run_js(f"if(window.updateStats) window.updateStats({cpu}, '{ram}', '{git_branch}', {errors})")

    def _get_git_branch(self) -> str:
        try:
            import subprocess
            res = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(Path(__file__).parent.parent.parent),
                capture_output=True,
                text=True,
                timeout=1
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
        return "main"

    # ========== INTERNAL IPC FROM JAVASCRIPT ==========

    def _on_title_change(self, title: str):
        if not title:
            return

        if title.startswith("DRAG:"):
            # Move entire window
            parts = title.split(":")
            if len(parts) == 3:
                try:
                    dx, dy = int(parts[1]), int(parts[2])
                    self.move(self.x() + dx, self.y() + dy)
                except ValueError:
                    pass

        elif title.startswith("CHAT:"):
            msg = title[5:]
            if self._on_chat_submit:
                self._on_chat_submit(msg)

        elif title.startswith("CHANGE_ACCEPT:"):
            fname = title[14:]
            if self._on_change_decision:
                self._on_change_decision("accept", fname)

        elif title.startswith("CHANGE_REJECT:"):
            fname = title[14:]
            if self._on_change_decision:
                self._on_change_decision("reject", fname)

        elif title.startswith("ACTION:"):
            action = title[7:]
            if action == "vrm_mode":
                if self._on_mode_switch:
                    self._on_mode_switch("vrm")
            elif self._on_quick_action:
                self._on_quick_action(action)

        elif title.startswith("MODE:"):
            mode = title[5:]
            if self._on_mode_switch:
                self._on_mode_switch(mode)

        elif title == "POMO_DONE":
            self.add_notification("success", "Focus Session Done!", "Great job! Take a 5 minute break.")

    def _execute_scheduled(self, func, args):
        try:
            func(*args)
        except Exception as e:
            logger.error(f"[Dock] Scheduled call failed: {e}")

    def _run_js(self, code: str) -> None:
        if self._is_closing:
            return
        QTimer.singleShot(0, lambda: self.web.page().runJavaScript(code))

    def _close(self) -> None:
        if self._is_closing:
            return
        self._is_closing = True
        if self._on_close:
            try:
                self._on_close()
            except Exception:
                pass
        try:
            self._app.quit()
        except Exception:
            pass

