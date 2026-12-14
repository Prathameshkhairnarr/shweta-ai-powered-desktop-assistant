"""Exercise installer/rollback with inert fixtures, never the real application."""
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class InstallTests(unittest.TestCase):
    def test_fresh_undo_is_repeatable_and_preserves_unrelated_files(self):
        Path('logs').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir='logs') as folder:
            root = Path(folder).resolve()
            package = root/'package'
            shutil.copytree('beta_package', package)
            app = package/'app'; app.mkdir()
            (app/'ShwetaBeta.exe').write_bytes(b'inert')
            (package/'checksums.json').write_text(json.dumps([{'path': 'ShwetaBeta.exe',
                'sha256': hashlib.sha256(b'inert').hexdigest()}]))
            target = root/'Programs/ShwetaBeta'
            marker = root/'personal-file.txt'; marker.write_text('preserve')
            result = subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',
                str(package/'Install.ps1'),'-Destination',str(target),'-NoShortcut'], capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            for _ in range(2):
                result = subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',
                    str(package/'UndoInstall.ps1')], capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertFalse(target.exists())
                self.assertEqual(marker.read_text(),'preserve')

    def test_traversal_manifest_is_rejected_without_installing(self):
        with tempfile.TemporaryDirectory(dir='logs') as folder:
            root = Path(folder).resolve()
            package = root/'package'; shutil.copytree('beta_package',package)
            (package/'app').mkdir()
            (package/'checksums.json').write_text(json.dumps([
                {'path':'../escape', 'sha256':'0'*64}, {'path':'ShwetaBeta.exe','sha256':'0'*64}]))
            target = root/'Programs/ShwetaBeta'
            result = subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',
                str(package/'Install.ps1'),'-Destination',str(target),'-NoShortcut'],capture_output=True,text=True,timeout=30)
            self.assertNotEqual(result.returncode,0)
            self.assertFalse(target.exists())

    def test_install_update_tamper_and_undo(self):
        Path('logs').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir='logs') as folder:
            root = Path(folder).resolve()
            package = root / 'package'; package.mkdir()
            shutil.copytree('beta_package', package, dirs_exist_ok=True)
            app = package / 'app'; app.mkdir()
            target = root / 'Programs' / 'ShwetaBeta'
            exe = app / 'ShwetaBeta.exe'
            def version(value):
                exe.write_text(value)
                (package / 'checksums.json').write_text(json.dumps([{
                    'path': 'ShwetaBeta.exe', 'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}]))
            def install():
                return subprocess.run(['powershell.exe','-NoProfile','-File',str(package/'Install.ps1'),
                    '-Destination',str(target),'-NoShortcut'],capture_output=True,text=True,timeout=30)
            version('version-one-inert-fixture')
            result = install(); self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual((target/'ShwetaBeta.exe').read_text(),'version-one-inert-fixture')

            version('version-two-inert-fixture')
            result = install(); self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual((target/'ShwetaBeta.exe').read_text(),'version-two-inert-fixture')
            exe.write_text('damaged')
            self.assertNotEqual(install().returncode,0)
            self.assertEqual((target/'ShwetaBeta.exe').read_text(),'version-two-inert-fixture')
            result = subprocess.run(['powershell.exe','-NoProfile','-File',str(package/'UndoInstall.ps1')],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual((target/'ShwetaBeta.exe').read_text(),'version-one-inert-fixture')
            result = subprocess.run(['powershell.exe','-NoProfile','-File',str(package/'UndoInstall.ps1')],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual((target/'ShwetaBeta.exe').read_text(),'version-one-inert-fixture')

    def test_source_rollback_restores_fixture(self):
        with tempfile.TemporaryDirectory(dir='logs') as folder:
            root = Path(folder).resolve()
            backup = root / '.rollback/public-beta-20261213'; backup.mkdir(parents=True)
            (backup/'manifest.json').write_text(json.dumps(['app.py']))
            (backup/'app.py').write_text('original')
            (root/'app.py').write_text('modified')
            shutil.copyfile('rollback-public-beta.ps1',root/'rollback-public-beta.ps1')
            result = subprocess.run(['powershell.exe','-NoProfile','-File',str(root/'rollback-public-beta.ps1')],
                capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual((root/'app.py').read_text(),'original')


if __name__ == '__main__':
    unittest.main()
