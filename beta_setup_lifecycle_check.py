"""Headless first-run connection test with a mocked server and temporary user data."""
import gc
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch


def main():
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ['SHWETA_BETA_MODE'] = '1'
    import torch
    from PyQt5 import QtWebEngineWidgets
    from PyQt5.QtCore import QTimer
    from PyQt5.QtWidgets import QApplication, QDialog, QLineEdit, QCheckBox, QPushButton
    from assistant.beta_setup import configure
    original = QDialog.exec_
    def accept_test_dialog(dialog):
        edits = dialog.findChildren(QLineEdit)
        edits[0].setText('https://example.invalid')
        edits[1].setText('non-secret-test-invitation-token-123')
        dialog.findChild(QCheckBox).setChecked(True)
        QTimer.singleShot(0, dialog.findChild(QPushButton).click)
        return original(dialog)
    with tempfile.TemporaryDirectory(dir='logs') as folder:
        with patch.dict(os.environ, {'LOCALAPPDATA': str(Path(folder).resolve())}), \
                patch('requests.get', return_value=Mock(status_code=200)), \
                patch.object(QDialog, 'exec_', accept_test_dialog):
            accepted = configure()
            gc.collect()
            alive = QApplication.instance() is not None
            saved = (Path(folder)/'ShwetaBeta/connection.json').exists()
            reused = configure()
    report = {'accepted': accepted, 'encrypted_settings_saved': saved,
              'saved_connection_reused': reused, 'application_survives_setup': alive,
              'offscreen': True, 'server_mocked': True, 'assistant_started': False}
    Path('logs/beta-setup-lifecycle-result.json').write_text(json.dumps(report, indent=2))
    print(json.dumps(report))
    raise SystemExit(not all((accepted, saved, reused, alive)))


if __name__ == '__main__':
    main()
