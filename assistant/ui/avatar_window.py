"""
Shweta 3D Avatar Window — PyQt5 + QWebEngineView + Local HTTP Server.
Serves VRM file via localhost to avoid file:// CORS issues.

This is now the PRIMARY UI for Shweta (replaces Tkinter).
Provides the same public API as the old AssistantUI:
  - set_state(state)
  - set_text(text)
  - set_mic_enabled(enabled)
  - schedule(func, *args)
  - run()
"""

import http.server
import logging
import os
import random
import sys
import threading
import time
import numpy as np
from collections import deque
from functools import partial
from pathlib import Path
from typing import Callable, Optional

from PyQt5.QtWidgets import QMainWindow, QApplication, QLabel, QWidget, QVBoxLayout, QSystemTrayIcon, QMenu, QAction, QSizeGrip
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineSettings, QWebEnginePage
from PyQt5.QtCore import QUrl, Qt, QTimer, QPoint, pyqtSignal, QObject, QMetaObject, Q_ARG
from PyQt5.QtGui import QColor, QFont, QCursor, QIcon, QPixmap

logger = logging.getLogger(__name__)

# Avatar files directory
from config import RESOURCE_ROOT
AVATAR_DIR = RESOURCE_ROOT / "assistant" / "ui" / "avatar"
HTTP_PORT = 8766 if os.getenv("SHWETA_BETA_MODE") == "1" else 8765


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    """Serve avatar files without ever touching sys.stderr.

    BaseHTTPRequestHandler.log_message() writes to sys.stderr for every
    request. Under pythonw.exe or a windowed PyInstaller build there is no
    console and sys.stderr is None, so that write raises mid-response and the
    browser gets ERR_EMPTY_RESPONSE. Route logs to the logger instead.
    """
    def log_message(self, fmt, *args):
        try:
            logger.debug("[http] " + (fmt % args))
        except Exception:
            pass


def _start_local_server():
    """Start a threaded HTTP server to serve avatar files (VRM, HTML)."""
    handler = partial(_QuietHandler, directory=str(AVATAR_DIR))
    # ThreadingHTTPServer so parallel resource loads (VRM + textures) don't stall.
    server = http.server.ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), handler)
    server.daemon_threads = True
    server.serve_forever()


class CustomWebEnginePage(QWebEnginePage):
    """Custom page subclass to redirect JavaScript console messages to Python logs."""
    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        logger.warning(f"[JS Console] Line {lineNumber} of {sourceID}: {message}")


class AvatarWindow(QMainWindow):
    """
    3D VRM Avatar window for Shweta AI Assistant.
    
    Drop-in replacement for AssistantUI (Tkinter).
    Same public API: set_state, set_text, set_mic_enabled, schedule, run.
    """

    # State constants (same as old AssistantUI)
    STATE_IDLE = "idle"
    STATE_LISTENING = "listening"
    STATE_THINKING = "thinking"
    STATE_SPEAKING = "speaking"

    # Qt signal for thread-safe UI updates from background threads
    _schedule_signal = pyqtSignal(object, tuple)

    def __init__(self, on_mic_click: Optional[Callable] = None, on_quick_action: Optional[Callable] = None,
                 on_close: Optional[Callable] = None, mode: Optional[str] = None,
                 on_text_submit: Optional[Callable] = None) -> None:
        # Create QApplication if not already running
        self._app = QApplication.instance()
        if self._app is None:
            self._app = QApplication(sys.argv)

        super().__init__()

        self.on_mic_click = on_mic_click
        self._on_quick_action = on_quick_action
        self._on_text_submit = on_text_submit
        self._on_close = on_close
        self._is_closing = False
        self.state = self.STATE_IDLE

        # --- UI mode: "interactive" (VRM avatar) or "serious" (orb + subtitles) ---
        if mode is None:
            try:
                import config
                mode = config.get_ui_mode()
            except Exception:
                mode = "interactive"
        self.mode = mode if mode in ("interactive", "serious") else "interactive"

        # Connect schedule signal (thread-safe cross-thread calls)
        self._schedule_signal.connect(self._execute_scheduled)

        # Start local HTTP server for VRM files
        self._server_thread = threading.Thread(target=_start_local_server, daemon=True)
        self._server_thread.start()

        # Window config
        self.setWindowTitle("Shweta")
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        # Size + position depend on the mode (serious = compact orb panel)
        self._apply_mode_geometry()

        # Central widget
        central = QWidget(self)
        self.setCentralWidget(central)
        central.setStyleSheet("background: transparent;")

        # --- WebEngine view ---
        self.web = QWebEngineView(central)
        self.web.setAttribute(Qt.WA_TranslucentBackground)
        self.web.setPage(CustomWebEnginePage(self.web))
        self.web.setGeometry(0, 0, self.width(), self.height())

        # Enable WebGL
        settings = self.web.settings()
        settings.setAttribute(QWebEngineSettings.WebGLEnabled, True)
        settings.setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls, True)

        # Background transparent
        self.web.page().setBackgroundColor(Qt.transparent)

        # Watch title changes for drag signals from JS
        self.web.page().titleChanged.connect(self._on_title_change)

        # --- Bottom labels removed — avatar takes full space ---
        # Text/status shown only via avatar's HTML overlay
        self._text_label = None
        self._status_label = None
        self._mic_hint = None

        # Mic enabled flag
        self._mic_enabled = True

        # Load page after short delay (server needs to start)
        QTimer.singleShot(500, self._load_page)

        # Drag state
        self._drag_pos = QPoint()
        self._dragging = False

        # Lip sync timer (for smooth decay when not speaking)
        self._lip_timer = QTimer(self)
        self._lip_timer.timeout.connect(self._decay_lip_sync)
        self._lip_timer.start(50)  # 20fps lip sync update
        self._current_lip_volume = 0.0

        # --- System Tray ---
        self._setup_tray()

        # --- Window Move/Shake Reaction System ---
        self._move_history: deque = deque(maxlen=20)
        self._last_move_pos: Optional[QPoint] = None
        self._shake_cooldown: bool = False
        self._settle_timer = QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.timeout.connect(self._on_settle)
        self._was_moved: bool = False
        self._last_shake_intensity: str = "slow"  # Track for settle reaction
        self._speak_reaction_fn: Optional[Callable] = None  # Set by main.py
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle_bored)
        self._idle_timer.start(600000)  # 10 minutes

        # Add resize grip to bottom right corner (transparent overlay)
        self.sizegrip = QSizeGrip(self)
        self.sizegrip.setStyleSheet("background: transparent;")
        self.sizegrip.raise_()

    # Voice reaction pools — now uses reaction_lines module for dramatic lines
    VOICE_REACTIONS = None  # Deprecated — using get_reaction_lines() instead

    def _setup_tray(self):
        """Setup system tray icon with right-click menu."""
        # Create tray icon (cyan circle as icon)
        pixmap = QPixmap(32, 32)
        pixmap.fill(QColor(0, 0, 0, 0))
        from PyQt5.QtGui import QPainter, QBrush
        painter = QPainter(pixmap)
        painter.setBrush(QBrush(QColor(0, 212, 255)))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(4, 4, 24, 24)
        painter.end()

        self._tray_icon = QSystemTrayIcon(QIcon(pixmap), self)
        self._tray_icon.setToolTip("Shweta AI Assistant")

        # Tray menu
        tray_menu = QMenu()
        show_action = QAction("Show Shweta", self)
        show_action.triggered.connect(self._tray_show)
        hide_action = QAction("Hide", self)
        hide_action.triggered.connect(self._tray_hide)
        # Mode toggle (Interactive avatar <-> Serious orb)
        self._mode_action = QAction("Switch Mode", self)
        self._mode_action.triggered.connect(self.toggle_mode)
        # Desktop companion (roam the screen)
        self._companion_action = QAction("Companion Mode (roam desktop)", self)
        self._companion_action.triggered.connect(self._toggle_companion)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._close)

        tray_menu.addAction(show_action)
        tray_menu.addAction(hide_action)
        tray_menu.addSeparator()
        tray_menu.addAction(self._mode_action)
        tray_menu.addAction(self._companion_action)
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self._tray_icon.setContextMenu(tray_menu)
        self._tray_icon.activated.connect(self._tray_activated)
        self._tray_icon.show()
        self._update_tray_mode_label()

    def _toggle_companion(self):
        if getattr(self, "_companion", False):
            self.stop_companion()
            self._companion_action.setText("Companion Mode (roam desktop)")
        else:
            # Premium gate — the roaming 3D companion is a paid feature.
            try:
                from assistant import premium
                if not premium.is_premium():
                    if not self._show_premium_dialog():
                        return  # user didn't unlock
            except Exception as e:
                logger.warning(f"[Premium] gate check failed: {e}")
            self.start_companion()
            self._companion_action.setText("Stop Companion (dock avatar)")

    def _show_premium_dialog(self) -> bool:
        """Ask for a premium key to unlock the roaming companion. True if unlocked."""
        try:
            from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel, QLineEdit,
                                         QPushButton, QMessageBox)
            from PyQt5.QtCore import Qt
            from PyQt5.QtGui import QFont
            from assistant import premium

            dlg = QDialog(self)
            dlg.setWindowTitle("Shweta Premium — 3D Roaming Avatar")
            dlg.setFixedSize(420, 250)
            dlg.setStyleSheet("""
                QDialog { background: #0a0f1a; }
                QLabel { color: #a855f7; }
                QLineEdit { background:#171826; color:#fff; border:1px solid #8b5cf6;
                    border-radius:8px; padding:9px; font-size:13px; }
                QPushButton { background:#8b5cf6; color:#fff; border-radius:8px;
                    padding:10px; font-size:14px; font-weight:bold; }
                QPushButton:hover { background:#a855f7; }
            """)
            lay = QVBoxLayout(dlg)
            lay.setSpacing(12)
            lay.setContentsMargins(28, 22, 28, 22)

            title = QLabel("✨  Unlock 3D Roaming Avatar")
            title.setFont(QFont("Segoe UI", 12, QFont.Bold))
            title.setAlignment(Qt.AlignCenter)
            sub = QLabel("Premium feature. Apni premium key paste karein.")
            sub.setStyleSheet("color:#8893a7; font-size:11px;")
            sub.setAlignment(Qt.AlignCenter)

            key_in = QLineEdit()
            key_in.setPlaceholderText("SHW-XXXXXXXX…")
            unlock = QPushButton("Unlock Premium")

            lay.addWidget(title)
            lay.addWidget(sub)
            lay.addWidget(key_in)
            lay.addWidget(unlock)

            res = {"ok": False}

            def on_unlock():
                ok, msg = premium.activate_premium(key_in.text())
                if ok:
                    res["ok"] = True
                    QMessageBox.information(dlg, "Premium Unlocked", f"✅ {msg}")
                    dlg.accept()
                else:
                    QMessageBox.warning(dlg, "Unlock Failed", f"❌ {msg}")
                    key_in.selectAll()
                    key_in.setFocus()

            unlock.clicked.connect(on_unlock)
            key_in.returnPressed.connect(on_unlock)
            dlg.exec_()
            return res["ok"]
        except Exception as e:
            logger.error(f"[Premium] dialog failed: {e}")
            return False

    def _update_tray_mode_label(self):
        """Keep the tray toggle label showing where a click will take you."""
        if getattr(self, "_mode_action", None) is None:
            return
        if self.mode == "serious":
            self._mode_action.setText("Switch to Interactive (Avatar)")
        else:
            self._mode_action.setText("Switch to Serious (Orb)")

    def _tray_activated(self, reason):
        """Handle tray icon clicks."""
        if reason == QSystemTrayIcon.DoubleClick:
            self._tray_show()

    def _tray_show(self):
        """Show window from tray."""
        self.show()
        self.activateWindow()

    def _tray_hide(self):
        """Hide window to tray — voice still works."""
        self.hide()
        self._was_hidden = True

    def _apply_mode_geometry(self):
        """Set window min-size / default-size / position for the current mode."""
        screen = QApplication.primaryScreen().geometry()
        if self.mode == "serious":
            # Apple live-activity dock: wide SHORT pill, anchored top-center.
            # Height kept tight so the single content row + bottom tab-bar fill it
            # with no empty vertical band.
            self.setMinimumSize(660, 86)
            self.resize(840, 94)
            self.move(int((screen.width() - 840) / 2), 12)
            # Show it, then auto-tuck to the top edge after a few idle seconds.
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(2000, self._dock_peek)
        else:
            # Full 3D avatar
            self.setMinimumSize(280, 400)
            self.resize(400, 650)
            self.move(screen.width() - 420, screen.height() - 710)

    def _page_for_mode(self) -> str:
        return "dock.html" if self.mode == "serious" else "viewer.html"

    def _load_page(self):
        """Load the mode's HTML via local HTTP server with cache bust."""
        import time
        bust = int(time.time())
        if getattr(self, "_companion", False):
            # Companion uses its own VRMA-animated page (three-vrm v3).
            self.web.setUrl(QUrl(f"http://127.0.0.1:{HTTP_PORT}/companion.html?companion=1&v={bust}"))
            return
        page = self._page_for_mode()
        self.web.setUrl(QUrl(f"http://127.0.0.1:{HTTP_PORT}/{page}?v={bust}"))

    def set_mode(self, mode: str) -> bool:
        """
        Switch UI mode live between 'interactive' (avatar) and 'serious' (orb).
        Persists the choice and reloads the appropriate page. Returns True if
        the mode actually changed.
        """
        mode = str(mode).lower()
        if mode not in ("interactive", "serious"):
            return False
        if mode == self.mode:
            return False
        self.mode = mode
        try:
            import config
            config.set_ui_mode(mode)
        except Exception:
            pass
        # Resize/reposition then reload the matching page
        self._apply_mode_geometry()
        self._load_page()
        # Re-apply current state once the new page has loaded
        QTimer.singleShot(900, lambda: self.set_state(self.state))
        self._update_tray_mode_label()
        return True

    def toggle_mode(self):
        """Flip between the two modes (used by the tray menu)."""
        self.set_mode("interactive" if self.mode == "serious" else "serious")

    # ========== DESKTOP COMPANION (premium) ==========
    # Full-body avatar that roams the bottom of the desktop (Desktop-Mate style):
    # peeks, walks around on its own (timepass), faces its direction, and can be
    # driven to a screen spot ("walk to the taskbar, then open the app").

    def set_facing(self, direction: int) -> None:
        self._run_js(f"if(window.setFacing) window.setFacing({int(direction)})")

    def set_look(self, nx: float, ny: float) -> None:
        self._run_js(f"if(window.setLook) window.setLook({nx:.3f},{ny:.3f})")

    def set_sit(self, on: bool) -> None:
        self._run_js(f"if(window.setSit) window.setSit({'true' if on else 'false'})")

    def _companion_snap_to_edge(self) -> None:
        """When dropped, if her feet are near the taskbar top or a window's top
        edge, snap her onto it and sit; otherwise stand."""
        if not getattr(self, "_companion", False):
            return
        try:
            feet_y = self.y() + self.height() - 12
            cx = self.x() + self.width() / 2.0
            avail = QApplication.primaryScreen().availableGeometry()
            taskbar_top = avail.y() + avail.height()
            edge_y = None
            # Generous taskbar snap: dropping her anywhere in the bottom band
            # snaps her onto the taskbar and sits (precise drop not required).
            if feet_y >= taskbar_top - 220:
                edge_y = taskbar_top
            else:
                import pygetwindow as gw
                for w in gw.getAllWindows():
                    try:
                        if not w.title or not w.title.strip():
                            continue
                        if w.width < 120 or w.height < 60:
                            continue
                        if w.left <= cx <= (w.left + w.width) and abs(w.top - feet_y) < 55:
                            edge_y = w.top
                            break
                    except Exception:
                        continue
            if edge_y is not None:
                self.move(self.x(), int(edge_y - self.height() + 12))
                self._comp_paused = True
                self.set_facing(0)
                self.set_sit(True)
                logger.info("[Companion] sitting on edge y=%s", edge_y)
            else:
                self.set_sit(False)
        except Exception:
            pass

    def _companion_cursor_tick(self) -> None:
        """Aim her gaze at the global mouse cursor."""
        if not getattr(self, "_companion", False):
            return
        try:
            from PyQt5.QtGui import QCursor
            p = QCursor.pos()
            cx = self.x() + self.width() / 2.0
            cy = self.y() + self.height() * 0.30     # head sits in the upper window
            sw = max(1.0, float(getattr(self, "_screen_w", 1920)))
            sh = max(1.0, float(getattr(self, "_screen_h", 1080)))
            nx = max(-1.0, min(1.0, (p.x() - cx) / (sw * 0.5)))
            ny = max(-1.0, min(1.0, (cy - p.y()) / (sh * 0.5)))
            self.set_look(nx, ny)
        except Exception:
            pass

    def start_companion(self) -> None:
        """Turn on the roaming full-body desktop companion."""
        if getattr(self, "_companion", False):
            return
        # Hard premium gate (defense in depth — any caller must be licensed).
        try:
            from assistant import premium
            if not premium.is_premium():
                logger.info("[Premium] companion blocked — not licensed.")
                return
        except Exception:
            return
        self._companion = True
        self.mode = "interactive"  # companion uses the VRM page
        # availableGeometry excludes the taskbar → her feet rest ON the taskbar
        # (the work-area bottom), never below it / off-screen.
        avail = QApplication.primaryScreen().availableGeometry()
        self._screen_x0 = avail.x()
        self._screen_w = avail.width()
        self._screen_h = avail.height()
        # Tall, narrow window so the full body fits; sit on the taskbar edge.
        self.setMinimumSize(200, 340)
        self.resize(260, 440)
        # Window bottom sits at the top of the taskbar; feet are near the window
        # bottom, so she stands ON the taskbar.
        self._comp_y = avail.y() + avail.height() - self.height()
        self.move(avail.x() + avail.width() - 320, self._comp_y)
        self._load_page()  # reloads with ?companion=1 → full-body camera
        # Walk/timepass state
        self._walk_target_x = self.x()
        self._walk_speed = 2.2
        self._comp_paused = False
        if not hasattr(self, "_comp_timer"):
            self._comp_timer = QTimer(self)
            self._comp_timer.timeout.connect(self._companion_tick)
        self._comp_timer.start(30)
        if not hasattr(self, "_comp_plan_timer"):
            self._comp_plan_timer = QTimer(self)
            self._comp_plan_timer.timeout.connect(self._companion_plan)
        self._comp_plan_timer.start(1)  # fires once, reschedules itself
        # Cursor awareness: poll the global mouse and aim her gaze at it.
        if not hasattr(self, "_comp_cursor_timer"):
            self._comp_cursor_timer = QTimer(self)
            self._comp_cursor_timer.timeout.connect(self._companion_cursor_tick)
        self._comp_cursor_timer.start(60)
        logger.info("[Companion] started")

    def stop_companion(self) -> None:
        if not getattr(self, "_companion", False):
            return
        self._companion = False
        if hasattr(self, "_comp_timer"):
            self._comp_timer.stop()
        if hasattr(self, "_comp_plan_timer"):
            self._comp_plan_timer.stop()
        if hasattr(self, "_comp_cursor_timer"):
            self._comp_cursor_timer.stop()
        self.set_facing(0)
        self._apply_mode_geometry()
        self._load_page()
        logger.info("[Companion] stopped")

    def _companion_plan(self) -> None:
        """Pick the next thing to do: wander to a new spot, or pause and idle."""
        import random
        self._comp_plan_timer.stop()
        if not getattr(self, "_companion", False):
            return
        # Stand a while in the VRMA idle, then walk (3/4-profile) to a new spot.
        if random.random() < 0.5:
            self._comp_paused = True
            self.set_facing(0)
            self._comp_plan_timer.start(random.randint(6000, 12000))
        else:
            self._comp_paused = False
            self.set_sit(False)   # stand up before walking
            x0 = getattr(self, "_screen_x0", 0) + 20
            x1 = getattr(self, "_screen_x0", 0) + self._screen_w - self.width() - 20
            self._walk_target_x = random.randint(x0, max(x0, x1))
            self._comp_plan_timer.start(random.randint(8000, 14000))

    def _companion_tick(self) -> None:
        """Move one step toward the walk target; face the direction."""
        if not getattr(self, "_companion", False) or getattr(self, "_comp_paused", False):
            return
        cur = self.x()
        dx = self._walk_target_x - cur
        if abs(dx) <= self._walk_speed:
            self.move(self._walk_target_x, self.y())
            self.set_facing(0)
            self._comp_paused = True
            return
        step = self._walk_speed if dx > 0 else -self._walk_speed
        self.set_facing(1 if dx > 0 else -1)
        self.move(int(cur + step), self.y())

    def walk_to_and_open(self, screen_x: int, on_arrive=None) -> None:
        """Walk the companion to a screen x, then run on_arrive (e.g. open app)."""
        if not getattr(self, "_companion", False):
            if on_arrive:
                on_arrive()
            return
        self._comp_paused = False
        self._walk_target_x = max(0, min(self._screen_w - self.width(), int(screen_x - self.width() / 2)))

        def _check():
            if abs(self.x() - self._walk_target_x) <= self._walk_speed + 1:
                self._arrive_timer.stop()
                if on_arrive:
                    try:
                        on_arrive()
                    except Exception:
                        pass
        self._arrive_timer = QTimer(self)
        self._arrive_timer.timeout.connect(_check)
        self._arrive_timer.start(60)

    # ========== PUBLIC API (same as old AssistantUI) ==========

    def set_state(self, state: str) -> None:
        """Set avatar state: idle, listening, thinking, speaking."""
        self.state = state
        self._run_js(f"if(window.setAvatarState) window.setAvatarState('{state}')")

        # Auto-hide: slide the dock into view whenever Shweta becomes active.
        if self.mode == "serious" and state != self.STATE_IDLE:
            self._dock_peek()

        if state == self.STATE_IDLE:
            # Reset lip sync when idle
            self.set_lip_sync(0.0)

    def set_text(self, text: str) -> None:
        """Set the display text (shown in avatar's HTML status area)."""
        # Escape quotes for JS
        escaped = text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")
        display = escaped[:100]
        self._run_js(f"if(window.setStatusText) window.setStatusText('{display}')")

    def set_mic_enabled(self, enabled: bool) -> None:
        """Enable/disable mic click."""
        self._mic_enabled = enabled

    def schedule(self, func: Callable, *args) -> None:
        """
        Thread-safe: schedule a function to run on the main Qt thread.
        Replaces Tkinter's root.after(0, func, *args).
        """
        if self._is_closing:
            return
        try:
            self._schedule_signal.emit(func, args)
        except RuntimeError:
            # Background workers can finish while Qt is shutting down.
            pass

    def run(self) -> None:
        """Start the Qt event loop (blocks like Tkinter mainloop)."""
        self.show()
        self._app.exec_()

    # ========== LIP SYNC API ==========

    def set_lip_sync(self, volume: float) -> None:
        """Set lip sync volume (0.0 to 1.0). Called from voice_output."""
        vol = max(0.0, min(1.0, volume))
        self._current_lip_volume = vol
        self._run_js(f"if(window.setLipSync) window.setLipSync({vol:.3f})")

    def set_emotion(self, emotion: str, intensity: float = 0.8) -> None:
        """Set avatar emotion: happy, angry, sad, surprised, relaxed, neutral."""
        self._run_js(f"if(window.setEmotion) window.setEmotion('{emotion}', {intensity:.2f})")

    def change_style(self, style_type: str) -> None:
        """Change avatar style/outfit: glasses, hair_accessory, jacket, color_shift."""
        self._run_js(f"if(window.changeStyle) window.changeStyle('{style_type}')")

    def trigger_micro_expression(self, expr_type: str, intensity: float = 0.3, duration: float = 2.0) -> None:
        """Trigger subtle facial micro-expression: eyebrow_raise, slight_smile, curious, pout, sleepy, think."""
        self._run_js(f"if(window.setMicroExpression) window.setMicroExpression('{expr_type}', {intensity:.2f}, {duration:.1f})")

    def trigger_idle_animation(self, anim_type: str) -> None:
        """Trigger autonomous idle animation: head_tilt_left, head_tilt_right, look_around, nod, sigh, stretch."""
        self._run_js(f"if(window.triggerIdleAnimation) window.triggerIdleAnimation('{anim_type}')")

    def show_chat_bubble(self, text: str, duration: float = 5.0) -> None:
        """Show translucent chat bubble with text. Auto-fades after duration seconds."""
        escaped = text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")
        display = escaped[:120]
        self._run_js(f"if(window.showChatBubble) window.showChatBubble('{display}', {duration})")

    def show_typing_bubble(self) -> None:
        """Show typing dots animation in chat bubble (thinking state)."""
        self._run_js("if(window.showTypingBubble) window.showTypingBubble()")

    def hide_chat_bubble(self) -> None:
        """Hide the chat bubble."""
        self._run_js("if(window.hideChatBubble) window.hideChatBubble()")

    # ========== DOCK (serious mode) PASS-THROUGHS ==========
    # These drive the live-activity dock. They are no-ops in avatar mode because
    # viewer.html doesn't define these JS functions (every call is guarded).

    @staticmethod
    def _js_str(s) -> str:
        return str(s).replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ")

    def set_vitals(self, time_str=None, battery=None, weather=None) -> None:
        a = "null" if time_str is None else f"'{self._js_str(time_str)}'"
        b = "null" if battery is None else f"'{self._js_str(battery)}'"
        c = "null" if weather is None else f"'{self._js_str(weather)}'"
        self._run_js(f"if(window.setVitals) window.setVitals({a},{b},{c})")

    def set_weather(self, city=None, temp=None, code=None) -> None:
        """Push live weather to the dock's Home weather card (city + temp + animated icon)."""
        a = "null" if city is None else f"'{self._js_str(city)}'"
        b = "null" if temp is None else f"'{self._js_str(str(temp))}'"
        c = "null" if code is None else f"{int(code)}"
        self._run_js(f"if(window.setWeather) window.setWeather({a},{b},{c})")

    def set_monitor(self, cpu=None, ram=None, disk=None, net=None) -> None:
        """Push live system stats to the dock's System-monitor tab (no-op in avatar mode)."""
        def _n(v):
            return "null" if v is None else f"{float(v):.0f}"
        d = "null" if net is None else f"'{self._js_str(net)}'"
        self._run_js(f"if(window.setMonitor) window.setMonitor({_n(cpu)},{_n(ram)},{_n(disk)},{d})")

    def set_next_event(self, title=None, time_str=None, in_mins=None) -> None:
        """Push the next reminder/meeting to the dock's Reminders tab (no-op in avatar mode)."""
        a = "null" if title is None else f"'{self._js_str(title)}'"
        b = "null" if time_str is None else f"'{self._js_str(time_str)}'"
        c = "null" if in_mins is None else f"{int(in_mins)}"
        self._run_js(f"if(window.setNextEvent) window.setNextEvent({a},{b},{c})")

    def set_now_playing(self, title, artist="", c1="#8b5cf6", c2="#22d3ee", source="") -> None:
        self._run_js(
            f"if(window.setNowPlaying) window.setNowPlaying('{self._js_str(title)}',"
            f"'{self._js_str(artist)}','{c1}','{c2}','{self._js_str(source)}')"
        )

    def set_music_progress(self, cur_sec, total_sec) -> None:
        """Push live playback position to the dock music tab (no-op in avatar mode)."""
        self._run_js(f"if(window.setMusicProgress) window.setMusicProgress({float(cur_sec):.1f},{float(total_sec):.1f})")

    def set_lyric(self, done="", cur="", rest="") -> None:
        self._run_js(
            f"if(window.setLyric) window.setLyric('{self._js_str(done)}',"
            f"'{self._js_str(cur)}','{self._js_str(rest)}')"
        )

    def set_lyrics_full(self, lines) -> None:
        """Push the full synced lyric list to the expanded Apple-style player.

        `lines` is a list of (seconds, text) pairs (or None to clear)."""
        import json as _json
        if not lines:
            self._run_js("if(window.setLyricsFull) window.setLyricsFull(null)")
            return
        arr = [[float(t), str(txt)] for (t, txt) in lines]
        payload = _json.dumps(arr, ensure_ascii=False)
        self._run_js(f"if(window.setLyricsFull) window.setLyricsFull({payload})")

    def clear_now_playing(self) -> None:
        self._run_js("if(window.clearNowPlaying) window.clearNowPlaying()")

    def set_timer_display(self, label, seconds) -> None:
        try:
            secs = int(seconds)
        except Exception:
            return
        self._run_js(f"if(window.startTimer) window.startTimer('{self._js_str(label)}',{secs})")

    def stop_timer_display(self) -> None:
        self._run_js("if(window.stopTimer) window.stopTimer()")

    def set_activity(self, kind, label, progress=-1) -> None:
        self._run_js(
            f"if(window.setActivity) window.setActivity('{self._js_str(kind)}',"
            f"'{self._js_str(label)}',{int(progress)})"
        )

    def clear_activity(self) -> None:
        self._run_js("if(window.clearActivity) window.clearActivity()")

    def set_steps(self, kind, steps) -> None:
        """steps: list of (text, status) where status is 'done'|'now'|'wait'."""
        import json as _json
        arr = [{"t": self._js_str(txt), "s": st} for (txt, st) in steps]
        self._run_js(f"if(window.setSteps) window.setSteps('{self._js_str(kind)}', {_json.dumps(arr)})")

    def ask_confirm(self, title, sub="") -> None:
        self._run_js(
            f"if(window.askConfirm) window.askConfirm('{self._js_str(title)}','{self._js_str(sub)}')"
        )

    def push_nudge(self, icon, title, desc="") -> None:
        self._run_js(
            f"if(window.pushNudge) window.pushNudge('{self._js_str(icon)}',"
            f"'{self._js_str(title)}','{self._js_str(desc)}')"
        )

    # ========== INTERNAL ==========

    def _execute_scheduled(self, func, args):
        """Execute a scheduled function on the main thread."""
        try:
            func(*args)
        except Exception as e:
            logger.error(f"Scheduled call failed: {e}")

    def _decay_lip_sync(self):
        """Smoothly decay lip sync to 0 when not actively speaking."""
        if self.state != self.STATE_SPEAKING and self._current_lip_volume > 0:
            self._current_lip_volume = max(0, self._current_lip_volume - 0.1)
            self._run_js(f"if(window.setLipSync) window.setLipSync({self._current_lip_volume:.3f})")

    def _run_js(self, code: str) -> None:
        """Run JavaScript in the WebEngine (thread-safe via QTimer)."""
        if self._is_closing:
            return
        QTimer.singleShot(0, lambda: self.web.page().runJavaScript(code))

    def _on_title_change(self, title):
        """Handle signals from JavaScript via title changes."""
        if title.startswith('DRAG:'):
            parts = title.split(':')
            if len(parts) == 3:
                try:
                    x, y = int(parts[1]), int(parts[2])
                    self.move(x, y)
                    # While the user drags her, stop auto-roaming and stay put
                    # where they drop her.
                    if getattr(self, "_companion", False):
                        self._comp_paused = True
                        self._walk_target_x = x
                        self.set_facing(0)
                except ValueError:
                    pass
        elif title.startswith('RESIZE:'):
            parts = title.split(':')
            if len(parts) == 3:
                try:
                    w, h = int(parts[1]), int(parts[2])
                    self.resize(w, h)
                except ValueError:
                    pass
        elif title == 'MIC_CLICK':
            # Avatar clicked — trigger mic
            if self._mic_enabled and self.on_mic_click:
                self.on_mic_click()
        elif title == 'EXPAND':
            self._dock_expand()
        elif title == 'COLLAPSE':
            self._dock_collapse()
        elif title == 'DROP':
            # Companion dropped after a drag — sit on a taskbar/window edge if near one.
            if getattr(self, "_companion", False):
                self._companion_snap_to_edge()
        elif title.startswith('CHAT:'):
            # Typed command or dock Haan/Nahi button — process as if spoken.
            text = title[5:].strip()
            if text and self._on_text_submit:
                try:
                    self._on_text_submit(text)
                except Exception as e:
                    logger.warning(f"Text submit failed: {e}")
        elif title.startswith('ACTION:'):
            # Quick action button clicked
            if self._on_quick_action:
                action_str = title[7:]  # Remove "ACTION:"
                self._on_quick_action(action_str)

    def _close(self) -> None:
        """Close the window and quit the app."""
        if self._is_closing:
            return
        self._is_closing = True
        if self._on_close:
            try:
                self._on_close()
            except Exception as e:
                logger.warning(f"Close callback failed: {e}")
        try:
            self._app.quit()
        except Exception:
            pass

    # ========== WINDOW MOVE/SHAKE REACTIONS ==========

    def set_speak_reaction_fn(self, fn: Callable) -> None:
        """Set the function to call for speaking reactions (from main.py)."""
        self._speak_reaction_fn = fn

    # ========== DOCK AUTO-HIDE (serious mode) ==========
    def _ensure_autohide(self):
        if getattr(self, "_autohide_ready", False):
            return
        from PyQt5.QtCore import QTimer
        self._autohide_ready = True
        self._dock_hidden = False
        self._mouse_inside = False
        self._dock_anim = None
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._dock_auto_hide)

    def _dock_peek_y(self):
        return 12

    def _dock_tuck_y(self):
        # Slide up so only a thin strip peeks at the screen's top edge.
        return 8 - self.height()

    def _animate_pos_y(self, to_y, dur=380):
        from PyQt5.QtCore import QPropertyAnimation, QEasingCurve, QPoint
        try:
            anim = QPropertyAnimation(self, b"pos")
            anim.setDuration(dur)
            anim.setStartValue(self.pos())
            anim.setEndValue(QPoint(self.x(), int(to_y)))
            anim.setEasingCurve(QEasingCurve.OutCubic)
            anim.start()
            self._dock_anim = anim  # keep a ref so it isn't GC'd mid-flight
        except Exception:
            self.move(self.x(), int(to_y))

    def _dock_peek(self):
        """Slide the dock fully into view and (re)start the idle-hide timer."""
        if self.mode != "serious":
            return
        self._ensure_autohide()
        if self._dock_hidden:
            self._dock_hidden = False
            self._animate_pos_y(self._dock_peek_y())
        self._hide_timer.stop()
        self._hide_timer.start(4500)

    def _dock_expand(self):
        """Grow the dock into the tall full-screen Apple-style music player."""
        if self.mode != "serious":
            return
        self._ensure_autohide()
        self._hide_timer.stop()
        self._dock_hidden = False
        self._dock_expanded = True
        self._dock_compact_geo = (self.x(), self.y(), self.width(), self.height())
        EW, EH = 420, 560
        scr = self._app.primaryScreen().availableGeometry()
        nx = int(scr.x() + (scr.width() - EW) / 2)
        ny = max(12, int(scr.y() + (scr.height() - EH) / 2))
        self.setMinimumSize(EW, EH)
        self.resize(EW, EH)
        self.move(nx, ny)

    def _dock_collapse(self):
        """Shrink back to the compact single-row dock."""
        if self.mode != "serious":
            return
        self._dock_expanded = False
        self.setMinimumSize(660, 86)
        geo = getattr(self, "_dock_compact_geo", None)
        if geo:
            x, y, w, h = geo
            self.resize(w, h)
            self.move(x, max(12, y))
        else:
            self.resize(840, 94)
        self._dock_peek()

    def _dock_auto_hide(self):
        if self.mode != "serious" or getattr(self, "_mouse_inside", False):
            return
        if getattr(self, "_dock_expanded", False):
            return
        if getattr(self, "state", "") in ("listening", "speaking"):
            self._hide_timer.start(2500)  # stay up while talking
            return
        self._dock_hidden = True
        self._animate_pos_y(self._dock_tuck_y())

    def enterEvent(self, event):
        self._mouse_inside = True
        if self.mode == "serious":
            self._ensure_autohide()
            self._hide_timer.stop()
            if self._dock_hidden:
                self._dock_hidden = False
                self._animate_pos_y(self._dock_peek_y())
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._mouse_inside = False
        if self.mode == "serious":
            self._ensure_autohide()
            self._hide_timer.stop()
            self._hide_timer.start(2000)
        super().leaveEvent(event)

    def moveEvent(self, event):
        """Track window movement for shake/drag reactions."""
        super().moveEvent(event)
        # Serious mode and companion roaming stay quiet — no playful move
        # reactions (the companion moves constantly, which would chatter nonstop).
        if self.mode == "serious" or getattr(self, "_companion", False):
            return
        current_pos = self.pos()

        if self._last_move_pos is None:
            self._last_move_pos = current_pos
            return

        dx = current_pos.x() - self._last_move_pos.x()
        dy = current_pos.y() - self._last_move_pos.y()
        self._last_move_pos = current_pos

        # Ignore OS snap (huge jumps)
        if abs(dx) > 200 or abs(dy) > 200:
            return

        # Record movement
        self._move_history.append((time.time(), dx, dy))
        self._was_moved = True

        # Reset settle timer (fires 1.5s after last movement)
        self._settle_timer.stop()
        self._settle_timer.start(1500)

        # Check for shake first (priority)
        shake = self._detect_shake()
        if shake:
            self._trigger_reaction(shake)
            return

        # Check direction from NET recent movement, not a single event. While
        # dragging, each move event's dx/dy is tiny, so a single-event threshold
        # missed slow drags (left reactions never fired). Summing the last ~0.4s
        # makes left/right/up/down all trigger reliably.
        now = time.time()
        recent = [(t, ddx, ddy) for (t, ddx, ddy) in self._move_history if now - t < 0.4]
        net_dx = sum(ddx for _, ddx, _ in recent)
        net_dy = sum(ddy for _, ddy, _ in recent)
        direction = self._detect_direction(net_dx, net_dy)
        if direction:
            self._trigger_reaction(direction)

    def _detect_shake(self) -> Optional[str]:
        """Detect rapid left-right shaking."""
        if len(self._move_history) < 6:
            return None

        now = time.time()
        recent = [(t, dx, dy) for t, dx, dy in self._move_history if now - t < 0.5]

        if len(recent) < 4:
            return None

        # Count direction changes (X axis)
        direction_changes = 0
        for i in range(1, len(recent)):
            if recent[i][1] != 0 and recent[i-1][1] != 0:
                if (recent[i][1] > 0) != (recent[i-1][1] > 0):
                    direction_changes += 1

        avg_speed = sum(abs(m[1]) for m in recent) / len(recent)

        if direction_changes >= 6 and avg_speed > 50:
            return "very_fast_shake"
        elif direction_changes >= 4 and avg_speed > 40:
            return "fast_shake"
        elif direction_changes >= 3 and avg_speed > 25:
            return "medium_shake"

        return None

    def _detect_direction(self, dx: int, dy: int) -> Optional[str]:
        """Detect drag direction from a single move event."""
        if abs(dx) > abs(dy):
            if dx < -20:
                return "left"
            elif dx > 20:
                return "right"
        else:
            if dy < -20:
                return "up"
            elif dy > 20:
                return "down"
        return None

    def _trigger_reaction(self, reaction_type: str) -> None:
        """Trigger dramatic avatar reaction with split delivery (burst + followup)."""
        if self._shake_cooldown:
            return

        # Set cooldown (2.5 seconds)
        self._shake_cooldown = True
        QTimer.singleShot(2500, self._reset_cooldown)

        # Track intensity for settle
        if "fast" in reaction_type or "shake" in reaction_type:
            self._last_shake_intensity = "fast"
        else:
            self._last_shake_intensity = "slow"

        # Get dramatic lines from reaction pool
        from assistant.skills.reaction_lines import get_reaction_lines
        burst_line, followup_line = get_reaction_lines(reaction_type)

        # Set emotion
        emotion_map = {
            "left": "curious",
            "right": "happy",
            "up": "happy",
            "down": "relaxed",
            "medium_shake": "surprised",
            "fast_shake": "surprised",
            "very_fast_shake": "surprised",
            "settle_slow": "relaxed",
            "settle_fast": "relaxed",
        }
        emotion = emotion_map.get(reaction_type, "neutral")
        intensity = 0.9 if "fast" in reaction_type else 0.7
        self.set_emotion(emotion, intensity)

        # Trigger JS animation
        self._run_js(f"if(window.setReactionAnimation) window.setReactionAnimation('{reaction_type}')")

        # Show chat bubble
        self.show_chat_bubble(burst_line, 3.0)

        # Speak burst immediately — pass the emotion so the VOICE matches the face.
        if self._speak_reaction_fn and burst_line:
            try:
                self._speak_reaction_fn(burst_line, emotion)
            except TypeError:
                self._speak_reaction_fn(burst_line)
            except Exception:
                pass

        # Speak followup after delay (split delivery for drama)
        if followup_line:
            def _speak_followup():
                self.show_chat_bubble(followup_line, 3.0)
                if self._speak_reaction_fn:
                    try:
                        self._speak_reaction_fn(followup_line, emotion)
                    except TypeError:
                        self._speak_reaction_fn(followup_line)
                    except Exception:
                        pass
            QTimer.singleShot(800, _speak_followup)

    def _reset_cooldown(self) -> None:
        """Reset shake cooldown."""
        self._shake_cooldown = False

    def _on_settle(self) -> None:
        """Called 1.5s after window stops moving."""
        if self._was_moved:
            self._was_moved = False
            if random.random() < 0.35:
                settle_type = "settle_fast" if self._last_shake_intensity == "fast" else "settle_slow"
                self._trigger_reaction(settle_type)

    def _on_idle_bored(self) -> None:
        """Called after long inactivity — stays professional: a calm, SILENT
        micro-expression only. Shweta never whines about being bored."""
        try:
            self.trigger_micro_expression("relaxed", 0.4, 3.0)
        except Exception:
            pass
        # Keep the timer alive for the next subtle cue
        self._idle_timer.start(600000)

    # ========== MOUSE EVENTS (click = mic, drag from top bar) ==========

    def mousePressEvent(self, event):
        """Click anywhere on window = start listening (like mic button)."""
        if event.button() == Qt.LeftButton:
            # Top 30px = drag
            if event.y() <= 30:
                self._drag_pos = event.globalPos() - self.frameGeometry().topLeft()
                self._dragging = True
            else:
                # Click on avatar area = mic click
                if self._mic_enabled and self.on_mic_click:
                    self.on_mic_click()

    def mouseMoveEvent(self, event):
        if self._dragging:
            self.move(event.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, event):
        self._dragging = False

    def resizeEvent(self, event):
        """Keep web view filling window on resize."""
        super().resizeEvent(event)
        w = self.width()
        h = self.height()
        if hasattr(self, 'web'):
            self.web.setGeometry(0, 0, w, h)
        if hasattr(self, 'sizegrip'):
            self.sizegrip.setGeometry(w - 20, h - 20, 20, 20)
            self.sizegrip.raise_()


def get_audio_volume(audio_chunk: np.ndarray) -> float:
    """Convert audio chunk (int16 or float32) to 0.0-1.0 for lip sync."""
    if audio_chunk is None or len(audio_chunk) == 0:
        return 0.0
    rms = np.sqrt(np.mean(audio_chunk.astype(np.float32) ** 2))
    return min(1.0, rms / 8000.0) ** 0.7


# --- STANDALONE (for testing) ---
if __name__ == "__main__":
    app = QApplication(sys.argv)
    win = AvatarWindow()
    win.show()
    sys.exit(app.exec_())
