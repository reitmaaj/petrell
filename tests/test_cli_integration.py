"""Exercise the actual command-line entry point, including filesystem errors."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import os
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from petrell import parse, format_document


ROOT = Path(__file__).resolve().parents[1]


def main(args, stdin=''):
    output, errors = StringIO(), StringIO()
    with patch.object(sys, 'argv', ['petrell', *map(str, args)]), patch.object(sys, 'stdin', StringIO(stdin)):
        with redirect_stdout(output), redirect_stderr(errors):
            runpy.run_module('petrell', run_name='__main__')
    return output.getvalue(), errors.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.world = self.root / 'world.pmr'
        self.brain = self.root / 'brain.pmr'
        self.world.write_text('go(). go()->send("p","start").', encoding='utf-8')
        self.brain.write_text('recv("world","start")->done().', encoding='utf-8')
        self.args = ['--world', self.world, '--brain', self.brain, '--players', 'p']

    def test_help(self):
        out = StringIO()
        with redirect_stdout(out), patch.object(sys, 'argv', ['petrell', '--help']):
            with self.assertRaises(SystemExit) as exc:
                runpy.run_module('petrell', run_name='__main__')
        self.assertEqual(exc.exception.code, 0)
        for option in ('--world', '--brain', '--players', '--rounds', '--world-budget', '--brain-budget', '--seed', '--format'):
            self.assertIn(option, out.getvalue())

    def test_format_and_idempotence(self):
        path = self.root / 'unicode.pmr'
        source = 'z("😀"). p(10). p(+02). p(2). h(X):-p(X). h(X)->q(X).'
        path.write_text(source, encoding='utf-8')
        out, err = main(['--format', path])
        self.assertFalse(err)
        self.assertEqual(out, format_document(parse(source)))
        path.write_text(out, encoding='utf-8')
        self.assertEqual(main(['--format', path])[0], out)

    def test_format_precedence_does_not_read_game_paths(self):
        out, err = main(['--format', self.brain, '--world', self.root / 'missing'])
        self.assertFalse(err)
        self.assertEqual(out, 'recv("world", "start") -> done().\n')

    def test_custom_players_and_paths(self):
        out, err = main(self.args, '1\n')
        self.assertFalse(err)
        self.assertIn('p> ', out)
        self.assertIn('1. recv("world", "start") -> done().', out)
        self.assertIn('No available actions.', out)

    def test_round_zero_has_no_player_prompt(self):
        out, err = main(self.args + ['--rounds', 0])
        self.assertEqual((out, err), ('', ''))

    def test_invalid_args(self):
        cases = (['--players', 'p', 'p'], ['--players', 'world'], ['--players', ''],
                 ['--players'], ['--rounds', '-1'], ['--world-budget', '0'],
                 ['--brain-budget', '-1'], ['--seed', 'foo'], ['--rounds', '1.5'], ['--unknown'])
        for args in cases:
            with self.subTest(args=args):
                out, err = StringIO(), StringIO()
                with patch.object(sys, 'argv', ['petrell', *args]), redirect_stdout(out), redirect_stderr(err):
                    with self.assertRaises(SystemExit) as exc:
                        runpy.run_module('petrell', run_name='__main__')
                self.assertEqual(exc.exception.code, 2)
                self.assertIn('error:', err.getvalue())
                self.assertFalse(out.getvalue())

    def test_brain_budget_and_world_budget_forwarded(self):
        self.brain.write_text('a(). a()->b(). b()->send("world","go").', encoding='utf-8')
        self.world.write_text('recv(P,"go")->loop(). loop()->loop().', encoding='utf-8')
        out, err = main(self.args + ['--brain-budget', 2, '--world-budget', 2], '1\n1\n')
        self.assertFalse(err)
        self.assertEqual(out.count('p> '), 2)
        self.assertIn('World transition budget exhausted; stopping.', out)

    def test_file_errors_and_parse_errors_are_not_silently_ignored(self):
        from petrell import ParseError
        with self.assertRaises(FileNotFoundError):
            main(['--format', self.root / 'missing'])
        self.brain.write_text('p(X).', encoding='utf-8')
        with self.assertRaises(ParseError):
            main(self.args)
        self.brain.write_bytes(b'\xff')
        with self.assertRaises(UnicodeDecodeError):
            main(self.args)
        self.brain.write_text('', encoding='utf-8')
        self.world.write_text('p(,).', encoding='utf-8')
        with self.assertRaises(ParseError):
            main(self.args)

    def test_subprocess_seeded_observatory_replay(self):
        root = ROOT / 'examples' / 'observatory'
        inputs = (root / 'runthroughs' / 'cooperative.txt').read_text(encoding='utf-8')
        args = [sys.executable, '-m', 'petrell', '--world', str(root / 'world.pmr'),
                '--brain', str(root / 'brain.pmr'), '--seed', '0']
        outputs = []
        for hash_seed in ('0', '37'):
            env = dict(os.environ, PYTHONHASHSEED=hash_seed)
            result = subprocess.run(args, cwd=ROOT, input=inputs, text=True, capture_output=True, timeout=20, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(result.stderr)
            self.assertIn('game_over("alice")', result.stdout)
            self.assertIn('No available actions.', result.stdout)
            outputs.append(result.stdout)
        self.assertEqual(outputs[0], outputs[1])

    def test_subprocess_invalid_document_nonzero_exit(self):
        self.world.write_text('broken(', encoding='utf-8')
        result = subprocess.run([sys.executable, '-m', 'petrell', '--world', str(self.world),
                                 '--brain', str(self.brain), '--players', 'p'], cwd=ROOT,
                                input='', text=True, capture_output=True, timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('ParseError', result.stderr)
        self.assertNotIn('p> ', result.stdout)
