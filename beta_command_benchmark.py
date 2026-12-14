"""Measure deterministic routing without running desktop or provider actions."""
import ast
import json
import statistics
import time
from pathlib import Path
from assistant.agent_system import MultiAgentBrain


def main():
    source = Path('assistant/agent_system.py').read_text(encoding='utf-8')
    shortcuts = {}
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'shortcuts' for t in node.targets):
            shortcuts = ast.literal_eval(node.value)
    cases = {text: value[0] for text, value in shortcuts.items()}
    cases.update({'open youtube': 'open_youtube', 'श्वेता यूट्यूब खोलो': 'open_youtube',
        'notepad kholo': 'open_notepad', 'calculator kholo': 'open_calculator',
        'open vscode': 'open_vscode', 'open spotify': 'open_spotify',
        '5 minute ka timer lagao': 'set_timer', 'type karo hello and goodbye': 'type_text',
        'note karo Milk and Bread': 'add_note', 'time batao': 'get_time',
        'volume up': 'volume_up', 'volume down': 'volume_down', 'battery batao': 'get_battery'})
    for app in ('chrome', 'brave', 'edge', 'firefox', 'discord', 'whatsapp', 'telegram',
                'paint', 'steam', 'settings', 'task manager', 'word', 'excel', 'powerpoint'):
        cases['open ' + app] = 'open_app'
    brain = MultiAgentBrain.__new__(MultiAgentBrain)
    timings, failures = [], []
    for text, expected in cases.items():
        started = time.perf_counter()
        response = brain._fast_path(text, 'system')
        timings.append((time.perf_counter() - started) * 1000)
        if not response or response.get('action') != expected:
            failures.append({'command': text, 'expected': expected, 'actual': response.get('action') if response else None})
    ordered = sorted(timings)
    report = {'scope': 'routing only; no microphone, app launch or network work',
              'commands': len(cases), 'failures': failures,
              'median_ms': round(statistics.median(timings), 3),
              'p95_ms': round(ordered[int((len(ordered)-1)*.95)], 3),
              'max_ms': round(max(timings), 3)}
    Path('logs').mkdir(exist_ok=True)
    Path('logs/public-beta-command-benchmark.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    raise SystemExit(bool(failures))


if __name__ == '__main__':
    main()
