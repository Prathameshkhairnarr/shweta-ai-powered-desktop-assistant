"""Check built Python code matches current source, ignoring only debug paths/lines."""
import marshal
import types
import hashlib
import json
from pathlib import Path
from PyInstaller.archive.readers import CArchiveReader


def normalize(code):
    constants = tuple(normalize(c) if isinstance(c, types.CodeType) else c for c in code.co_consts)
    return code.replace(co_filename='<source>', co_firstlineno=1, co_linetable=b'', co_consts=constants)


def main():
    archive = CArchiveReader('dist_beta/ShwetaBeta/ShwetaBeta.exe')
    pyz = archive.open_embedded_archive('PYZ.pyz')
    from dotenv import dotenv_values
    secrets = [value for name, value in dotenv_values('.env').items()
               if value and len(value) >= 12 and any(word in name for word in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD'))]
    def contains_secret(code):
        constants = code.co_consts if isinstance(code, types.CodeType) else code
        for constant in constants:
            if isinstance(constant, types.CodeType) and contains_secret(constant):
                return True
            if isinstance(constant, (tuple, frozenset)) and contains_secret(constant):
                return True
            if isinstance(constant, str) and any(secret in constant for secret in secrets):
                return True
            if isinstance(constant, bytes) and any(secret.encode() in constant for secret in secrets):
                return True
        return False
    checked, mismatches, leaks = 0, [], []
    for name in pyz.toc:
        actual = pyz.extract(name)
        if isinstance(actual, types.CodeType) and contains_secret(actual):
            leaks.append(name)
        if not (name.startswith(('assistant.', 'agent.')) or name in ('main', 'config', 'beta_self_test', 'avatar_window')):
            continue
        path = Path(name.replace('.', '/')).with_suffix('.py')
        if name == 'avatar_window':
            path = Path('assistant/ui/avatar_window.py')
        if not path.exists():
            path = Path(name.replace('.', '/')) / '__init__.py'
        if not path.exists():
            continue
        expected = compile(path.read_bytes(), str(path), 'exec', optimize=0)
        checked += 1
        if normalize(expected) != normalize(actual):
            mismatches.append(name)
    expected = compile(Path('beta_main.py').read_bytes(), 'beta_main.py', 'exec')
    if normalize(expected) != normalize(marshal.loads(archive.extract('beta_main'))):
        mismatches.append('beta_main')
    for name, entry in archive.toc.items():
        if entry[-1] == 's' and contains_secret(marshal.loads(archive.extract(name))):
            leaks.append(name)
    print('Source modules checked:', checked + 1)
    print('Stale modules:', mismatches)
    print('Embedded credential findings:', leaks)
    report = {'source_modules_checked': checked + 1, 'stale_modules': mismatches,
              'embedded_credential_findings': leaks,
              'exe_sha256': hashlib.sha256(Path('dist_beta/ShwetaBeta/ShwetaBeta.exe').read_bytes()).hexdigest()}
    Path('logs/beta-final-archive-check.json').write_text(json.dumps(report, indent=2))
    raise SystemExit(bool(mismatches or leaks))


if __name__ == '__main__':
    main()
