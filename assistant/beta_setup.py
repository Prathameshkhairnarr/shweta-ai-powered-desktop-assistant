"""First-run beta connection setup. Tokens are protected with Windows DPAPI."""
import base64
import json
import os
import sys
from pathlib import Path

_application = None  # Keep Qt alive between the setup dialog and the avatar window.


def configure():
    global _application
    import torch  # Load Torch native DLLs before Qt on Windows.
    import win32crypt
    from PyQt5 import QtWebEngineWidgets  # Initialize WebEngine before QApplication.
    from PyQt5.QtWidgets import (QApplication, QDialog, QVBoxLayout, QLabel,
        QLineEdit, QPushButton, QMessageBox, QCheckBox)
    from PyQt5.QtGui import QFont
    folder = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "ShwetaBeta"
    settings = folder / "connection.json"
    if settings.exists() and "--setup" not in sys.argv:
        try:
            saved = json.loads(settings.read_text(encoding="utf-8"))
            token = win32crypt.CryptUnprotectData(base64.b64decode(saved["token"]), None, None, None, 0)[1].decode()
            os.environ.update(SHWETA_BETA_URL=saved["url"], SHWETA_BETA_TOKEN=token)
            from assistant.beta_client import credentials
            return bool(credentials())
        except Exception:
            os.environ.pop("SHWETA_BETA_TOKEN", None)
    _application = QApplication.instance() or QApplication(sys.argv)
    app = _application
    app.setFont(QFont('Segoe UI', 10))
    dialog = QDialog()
    dialog.setWindowTitle("Shweta Public Beta — Connect")
    dialog.setMinimumWidth(460)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel("Enter the server URL and personal beta token supplied by the owner."))
    url = QLineEdit(os.getenv("SHWETA_BETA_URL", "")); url.setPlaceholderText("https://your-beta-server")
    token = QLineEdit(); token.setEchoMode(QLineEdit.Password); token.setPlaceholderText("Your personal beta token")
    consent = QCheckBox("I agree to send recorded commands and AI requests to the beta service.")
    privacy = QLabel("Basic desktop commands run locally. Voice recognition and generated replies use online providers.\n"
                     "Mute the microphone or quit Shweta to stop listening. Your token is protected for this Windows account.")
    privacy.setWordWrap(True)
    credit = QLabel("Shweta avatar: iMGokuu (used with project-owner permission).")
    button = QPushButton("Connect and start")
    for widget in (url, token, privacy, credit, consent, button):
        layout.addWidget(widget)

    def connect():
        if not consent.isChecked():
            QMessageBox.information(dialog, "Consent needed", "Please review and accept the voice-data notice.")
            return
        try:
            os.environ.update(SHWETA_BETA_URL=url.text().strip(), SHWETA_BETA_TOKEN=token.text().strip())
            from assistant.beta_client import credentials
            import requests
            endpoint, access = credentials()
            response = requests.get(endpoint + "/v1/session", headers={"Authorization": "Bearer " + access},
                                    timeout=8, allow_redirects=False)
            if response.status_code != 200:
                raise ValueError("Server rejected this beta token")
            folder.mkdir(parents=True, exist_ok=True)
            encrypted = win32crypt.CryptProtectData(access.encode(), "Shweta beta token", None, None, None, 0)
            temp = settings.with_suffix(".tmp")
            temp.write_text(json.dumps({"url": endpoint, "token": base64.b64encode(encrypted).decode()}), encoding="utf-8")
            temp.replace(settings)
            dialog.accept()
        except Exception:
            QMessageBox.warning(dialog, "Could not connect", "Check the server URL, beta token and internet connection.")
    button.clicked.connect(connect)
    return dialog.exec_() == QDialog.Accepted
