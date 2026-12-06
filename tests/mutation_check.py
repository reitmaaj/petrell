"""Targeted mutation adequacy check for the frozen engine (not normal discovery).

Run from the root with python tests/mutation_check.py. Each mutation is made
only in a disposable copy. The chosen test module must pass the baseline and
fail on the mutant. A syntax error, timeout or test collection failure does not
count as killing a mutant.
"""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
# (description, engine file, exact original fragment, replacement, test module)
MUTANTS = (
    ('omit identifier NFC normalization', 'pmr.py',
     "return unicodedata.normalize('NFC', source[start:i])", 'return source[start:i]', 'test_text_conformance'),
    ('allow unbound rewrite outputs', 'pmr.py',
     'if variables(self.rhs) - variables(self.lhs):', 'if False:', 'test_text_conformance'),
    ('allow unbound Horn heads', 'pmr.py',
     'if variables((self.head,)) - variables(self.body):', 'if False:', 'test_text_conformance'),
    ('lose fact multiplicity in printer', 'pmr.py',
     "(format_atom(a) + '.\\n') * state[a]", "(format_atom(a) + '.\\n') * bool(state[a])", 'test_text_conformance'),
    ('omit integer sign in printer', 'pmr.py',
     "sign = '-' if n < 0 else ''", "sign = ''", 'test_text_conformance'),
    ('stop after nonrecursive seeds', 'evaluator.py',
     'while recursive and delta:', 'while False and recursive and delta:', 'test_calculus_properties'),
    ('reuse stale Horn dependency results', 'evaluator.py',
     'if old is not None and old[0] == key:', 'if old is not None:', 'test_calculus_properties'),
    ('forget resource reservation in matching', 'evaluator.py',
     'remaining[fact] -= 1', 'remaining[fact] -= 0', 'test_calculus_properties'),
    ('ignore stale derived guards in application', 'evaluator.py',
     'or not guards <= self.derived', 'or False', 'test_calculus_properties'),
    ('omit batch resource check', 'evaluator.py',
     'or any(self._state[a] < n for a, n in lhs.items())', 'or False', 'test_calculus_properties'),
    ('invalidate exactly sufficient resource demand', 'network.py',
     'entries[-1][0] > remaining[a]', 'entries[-1][0] >= remaining[a]', 'test_calculus_properties'),
    ('collapse repeated messages', 'network.py',
     "[Atom('recv', (name, topic, *payload))] += count", "[Atom('recv', (name, topic, *payload))] += 1", 'test_network_transactions'),
    ('forge source as destination', 'network.py',
     "Atom('recv', (name, topic, *payload))", "Atom('recv', (dest, topic, *payload))", 'test_network_transactions'),
    ('deliver before barrier to active recipients', 'network.py',
     'self._outbox.setdefault(dest, Counter()).update(inbox)',
     'self._outbox.setdefault(dest, Counter()).update(inbox)\n                    if dest in self._states:\n                        self._states[dest] = self._states[dest] + inbox', 'test_network_transactions'),
    ('commit on automatic phase error', 'network.py',
     'except BaseException:\n            phase.abort()', 'except BaseException:\n            phase.commit()', 'test_network_transactions'),
    ('commit world before quiescence', 'game.py',
     "if not phase.options('world'):", 'if True:', 'test_game_scheduler'),
    ('ignore private deliberation budget', 'game.py',
     'Policy(select_player, brain_budget)', 'Policy(select_player, 1)', 'test_game_scheduler'),
    ('treat pass as last action', 'repl.py',
     'return options[number - 1] if number else None', 'return options[number - 1]', 'test_game_scheduler'),
)


def run_tests(root, module):
    return subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests',
                           '-p', module + '.py', '-q'], cwd=root, text=True,
                          capture_output=True, timeout=30)


def main():
    modules = sorted({m[-1] for m in MUTANTS})
    for module in modules:
        result = run_tests(ROOT, module)
        if result.returncode:
            raise RuntimeError(f'baseline {module} failed:\n{result.stderr}')
    killed = 0
    with TemporaryDirectory(prefix='petrell-mutation-') as tmp:
        root = Path(tmp)
        shutil.copytree(ROOT / 'petrell', root / 'petrell', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'tests', root / 'tests', ignore=shutil.ignore_patterns('__pycache__'))
        for name, file, original, replacement, module in MUTANTS:
            path = root / 'petrell' / file
            pristine = (ROOT / 'petrell' / file).read_text(encoding='utf-8')
            if pristine.count(original) != 1:
                raise RuntimeError(f'{name}: mutation anchor missing or ambiguous')
            changed = pristine.replace(original, replacement)
            compile(changed, str(path), 'exec')
            path.write_text(changed, encoding='utf-8')
            shutil.rmtree(root / 'petrell' / '__pycache__', ignore_errors=True)
            try:
                result = run_tests(root, module)
                report = result.stderr
                # The harness only counts failures from a collected suite.
                if result.returncode == 1 and 'Ran ' in report and 'FAILED (' in report and '_FailedTest' not in report:
                    print('KILLED', name, flush=True)
                    killed += 1
                else:
                    print('SURVIVED OR INVALID', name, result.returncode, report, flush=True)
            finally:
                path.write_text(pristine, encoding='utf-8')
                shutil.rmtree(root / 'petrell' / '__pycache__', ignore_errors=True)
    print(f'{killed}/{len(MUTANTS)} mutants killed')
    return int(killed != len(MUTANTS))


if __name__ == '__main__':
    raise SystemExit(main())
