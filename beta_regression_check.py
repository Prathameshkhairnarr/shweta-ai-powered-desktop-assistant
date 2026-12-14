"""Run mocked/offline regressions and write machine-readable release evidence."""
import hashlib
import json
import unittest
from pathlib import Path


def main():
    names = ['security_fix_tests', 'command_latency_tests', 'beta_backend_tests',
             'beta_readiness_tests', 'beta_install_tests', 'google_stt_security_tests']
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    report = {'tests_run': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'skipped': len(result.skipped),
              'successful': result.wasSuccessful(),
              'scope': 'Mocked desktop/provider actions; installer uses inert files.',
              'test_files_sha256': {name: hashlib.sha256(Path(name+'.py').read_bytes()).hexdigest() for name in names}}
    Path('logs/beta-final-regressions.json').write_text(json.dumps(report, indent=2))
    raise SystemExit(not result.wasSuccessful())


if __name__ == '__main__':
    main()
