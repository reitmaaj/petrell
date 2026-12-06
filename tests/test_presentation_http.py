"""Integration and end-to-end tests with a real, local OpenAI-compatible mock."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
import importlib.util
import json
import os
import subprocess
import socket
import sys
import unittest
from unittest.mock import patch

from petrell import Atom, Game, parse
from petrell.presentation import (Config, HTTPModel, LLMConfig, LLMPresenter, ModelError,
                                   PresentationConfig, PresentationSession, SymbolicPresenter, make_frame)
from petrell.repl import run_repl
from test_presentation_rendering import frame, reply

ROOT = Path(__file__).resolve().parents[1]
HAS_HTTPX = importlib.util.find_spec('httpx') is not None


def envelope(value):
    return json.dumps({'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(value)}}]}).encode()


def successful(payload, index):
    return 200, {}, envelope(reply(payload))


@contextmanager
def mock_server(respond=successful):
    """Real loopback HTTP; capture wire payloads, headers and paths."""
    calls = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def setup(self):
            super().setup()
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def log_message(self, *args):
            pass

        def handle(self):
            try:
                super().handle()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers['Content-Length']))
            body = json.loads(raw)
            payload = json.loads(body['messages'][1]['content'])
            headers = dict(self.headers)
            headers['_test_peer_port'] = self.client_address[1]
            calls.append((self.path, headers, body, payload, len(raw)))
            status, headers, data = respond(payload, len(calls))
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                for key, value in headers.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}/v1', calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


@contextmanager
def presenter(url, *, presentation=None, **kw):
    cfg = Config(LLMConfig(base_url=url, model='mock-model', **kw),
                 presentation or PresentationConfig(backend='llm'))
    model = HTTPModel(cfg.llm)
    p = LLMPresenter(model, cfg, 'A trusted description; not game rules.')
    try:
        yield p
    finally:
        p.close()


@unittest.skipUnless(HAS_HTTPX, 'install requirements-llm.txt to run HTTP tests')
class HTTPTests(unittest.TestCase):
    def test_wire_payload_and_auth_and_connection_reuse(self):
        with mock_server() as (url, calls), presenter(url, api_key='test-secret', token_parameter='max_completion_tokens', json_mode=False) as p:
            f = frame(3)
            r = p.render(f)
            self.assertEqual(r.source, 'llm')
            self.assertEqual([x.text for x in r.options], ['Action 1', 'Action 2', 'Action 3'])
            p.render(replace(f, epoch=99))
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0][1]['_test_peer_port'], calls[1][1]['_test_peer_port'])
            path, headers, body, payload, size = calls[0]
            self.assertEqual(path, '/v1/chat/completions')
            self.assertEqual(headers['Authorization'], 'Bearer test-secret')
            self.assertEqual(body['model'], 'mock-model')
            self.assertEqual(body['max_completion_tokens'], 4096)
            self.assertNotIn('max_tokens', body)
            self.assertNotIn('response_format', body)
            self.assertNotIn('test-secret', json.dumps(body))
            self.assertEqual(payload['component'], 'alice')
            self.assertEqual(payload['context'], 'A trusted description; not game rules.')
            self.assertNotIn('tools', body)

    def test_no_auth_header_for_local_keyless_provider(self):
        with mock_server() as (url, calls), presenter(url) as p:
            self.assertEqual(p.render(frame()).source, 'llm')
            self.assertNotIn('Authorization', calls[0][1])
            self.assertEqual(calls[0][2]['response_format'], {'type': 'json_object'})

    def test_redirect_never_forwards_credentials(self):
        with mock_server() as (target, target_calls):
            with mock_server(lambda p, i: (307, {'Location': target + '/chat/completions'}, b'')) as (url, calls):
                with presenter(url, api_key='secret', retries=3) as p:
                    self.assertTrue(p.render(frame()).fallback)
                self.assertEqual(len(calls), 1)
                self.assertFalse(target_calls)

    def test_proxy_environment_ignored(self):
        with mock_server() as (url, calls), patch.dict(os.environ, {'HTTP_PROXY': 'http://127.0.0.1:1', 'ALL_PROXY': 'http://127.0.0.1:1', 'NO_PROXY': ''}):
            with presenter(url) as p:
                self.assertEqual(p.render(frame()).source, 'llm')
            self.assertEqual(len(calls), 1)

    def test_retryable_status_and_permanent_status(self):
        for status in (429, 500, 503, 401, 403, 400, 404):
            with self.subTest(status=status):
                def respond(payload, i):
                    return (status, {}, b'secret provider diagnostic') if i == 1 else successful(payload, i)
                with mock_server(respond) as (url, calls), presenter(url, retries=1) as p:
                    r = p.render(frame())
                    retryable = status == 429 or status >= 500
                    self.assertEqual(len(calls), 2 if retryable else 1)
                    self.assertEqual(r.fallback, not retryable)
                    self.assertNotIn('secret provider diagnostic', r.narrative)

    def test_bad_envelope_invalid_json_refusal_and_tool_calls(self):
        invalid = [b'not-json', b'{}', b'{"choices":[]}', b'{"choices":[null]}',
                   b'{"choices":[{"message":{"content":3}}]}',
                   b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}',
                   b'{"choices":[{"message":{"refusal":"no","content":"{}"}}]}',
                   b'{"choices":[{"message":{"tool_calls":[{}],"content":"{}"}}]}',
                   b'{"choices":[{"message":{"content":"{\\"narrative\\":\\"a\\",\\"narrative\\":\\"b\\",\\"options\\":[]}"}}]}',
                   envelope({'narrative': 'invented', 'options': [{'id': 99, 'text': 'fake'}]})]
        for data in invalid:
            with self.subTest(data=data[:60]), mock_server(lambda p, i: (200, {}, data)) as (url, calls), presenter(url, retries=0) as p:
                r = p.render(frame())
                self.assertTrue(r.fallback)
                self.assertEqual(r.options, SymbolicPresenter().render(frame()).options)
                self.assertEqual(len(calls), 1)

    def test_response_byte_limit_and_compression_rejected(self):
        for headers, data in (({}, b'x'*30000), ({'Content-Encoding': 'gzip'}, b'x')):
            with mock_server(lambda p, i: (200, headers, data)) as (url, calls), presenter(url, max_response_bytes=1024, retries=3) as p:
                self.assertTrue(p.render(frame()).fallback)
                self.assertEqual(len(calls), 1)

    def test_timeout_falls_back(self):
        def delayed(payload, i):
            sleep(.12)
            return successful(payload, i)
        with mock_server(delayed) as (url, calls), presenter(url, timeout=.03, retries=0) as p:
            self.assertTrue(p.render(frame()).fallback)
            self.assertEqual(len(calls), 1)

    def test_real_wire_chunking_and_no_omissions(self):
        with mock_server() as (url, calls), presenter(url, max_request_bytes=3800, max_options_per_request=5, max_chunks=128) as p:
            f = frame(50)
            result = p.render(f)
            self.assertEqual(result.source, 'llm')
            self.assertEqual([x.id for x in result.options], list(range(1, 51)))
            self.assertGreater(len(calls), 1)
            for call in calls:
                self.assertLessEqual(call[4], 3800)
                self.assertLessEqual(len(call[3]['options']), 5)
            self.assertEqual([x['id'] for call in calls for x in call[3]['options']], list(range(1, 51)))

    def test_missing_optional_dependency_is_clear(self):
        from petrell.presentation import ConfigError
        with patch.dict(sys.modules, {'httpx': None}):
            with self.assertRaisesRegex(ConfigError, 'requires httpx'):
                HTTPModel(LLMConfig(model='mock'))


WORLD = '''secret("WORLD_ONLY"). seed().
seed()->send("alice","start","ALICE_ONLY"),send("bob","start","BOB_ONLY").
recv(P,"act",A)->send(P,"end",A).
'''
BRAIN = '''recv("world","start",X)->thought("left",X).
recv("world","start",X)->thought("right",X).
considering(A):-thought(A,X).
thought(A,X),considering(A)->send("world","act",A).
recv("world","end",A)->game_over(A).
'''
INPUT = '2\n1\n1\n1\n1\n1\n'


@unittest.skipUnless(HAS_HTTPX, 'install requirements-llm.txt to run E2E tests')
class EndToEndTests(unittest.TestCase):
    def cli(self, url, *, mode='decision', env_only=False, extra=(), input_text=INPUT, config_overrides=None):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'world.pmr').write_text(WORLD, encoding='utf-8')
            (root/'brain.pmr').write_text(BRAIN, encoding='utf-8')
            (root/'presentation.txt').write_text('Describe choices accurately.', encoding='utf-8')
            env = {k: v for k, v in os.environ.items() if not k.startswith('PETRELL_')}
            env['PYTHONPATH'] = str(ROOT)
            if env_only:
                env.update(PETRELL_PRESENTATION='llm', PETRELL_LLM_MODEL='mock', PETRELL_LLM_BASE_URL=url,
                           PETRELL_LLM_API_KEY='mock-key', PETRELL_PRESENTATION_MODE=mode, PETRELL_LLM_RETRIES='0')
            else:
                config = {'llm': {'base_url': url, 'model': 'mock', 'api_key': 'mock-key', 'retries': 0},
                          'presentation': {'backend': 'llm', 'mode': mode}}
                if config_overrides:
                    config['llm'].update(config_overrides)
                (root/'conf.json').write_text(json.dumps(config), encoding='utf-8')
            args = [sys.executable, '-m', 'petrell', '--world', 'world.pmr', '--brain', 'brain.pmr', '--brain-budget', '2', *extra]
            return subprocess.run(args, cwd=root, env=env, input=input_text, text=True, capture_output=True, timeout=30)

    def test_cli_file_and_env_config_complete_same_game(self):
        for env_only in (False, True):
            with self.subTest(env_only=env_only), mock_server() as (url, calls):
                result = self.cli(url, env_only=env_only)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('No available actions.', result.stdout)
                self.assertIn('1. Action 1\n2. Action 2', result.stdout)
                self.assertFalse(result.stderr)
                self.assertTrue(calls)
                for _, headers, body, data, _ in calls:
                    self.assertEqual(headers['Authorization'], 'Bearer mock-key')
                    self.assertEqual(data['context'], 'Describe choices accurately.')
                    text = json.dumps(data)
                    self.assertNotIn('WORLD_ONLY', text)
                    self.assertNotIn('BOB_ONLY' if data['component'] == 'alice' else 'ALICE_ONLY', text)
                    self.assertNotIn('mock-key', json.dumps(body))
                payloads = [c[3] for c in calls]
                self.assertTrue(any(p['kind'] == 'decision' and 'considering(\\"right\\")' in json.dumps(p['derived']) for p in payloads if p['component'] == 'alice'))
                for name, result_value in (('alice', 'right'), ('bob', 'left')):
                    final = [p for p in payloads if p['component'] == name and p['kind'] == 'round'][-1]
                    self.assertIn({'atom': f'game_over("{result_value}")', 'count': '1'}, final['state'])

    def test_cli_symbolic_default_and_explicit_disable_make_no_requests(self):
        with mock_server() as (url, calls):
            result = self.cli(url, extra=('--presentation', 'symbolic'))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(calls)
            self.assertIn('thought("right", "ALICE_ONLY")', result.stdout)
            self.assertNotIn('Action 1', result.stdout)

    def test_cli_bad_model_keeps_original_numbered_choices(self):
        def malformed(payload, i):
            return 200, {}, envelope({'narrative': '\x1b[2J INJECTED', 'options': [{'id': 999, 'text': 'fake'}]})
        with mock_server(malformed) as (url, calls):
            result = self.cli(url)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('LLM presentation unavailable', result.stdout)
            self.assertIn('game_over("right")', result.stdout)
            self.assertIn('game_over("left")', result.stdout)
            self.assertNotIn('INJECTED', result.stdout)
            self.assertNotIn('\x1b', result.stdout)
            self.assertNotIn('999.', result.stdout)

    def test_round_mode_translates_all_menus_without_staged_state(self):
        with mock_server() as (url, calls):
            result = self.cli(url, mode='round')
            self.assertEqual(result.returncode, 0, result.stderr)
            menus = [c[3] for c in calls if c[3]['options']]
            self.assertEqual(len(menus), 6)
            self.assertTrue(all(p['kind'] == 'menu' and not p['state'] for p in menus))
            self.assertTrue(any(c[3]['kind'] == 'round' for c in calls))

    def test_trace_spectator_opt_in_only(self):
        for spectator in (False, True):
            with self.subTest(spectator=spectator), mock_server() as (url, calls):
                result = self.cli(url, mode='trace', extra=('--spectator',) if spectator else ())
                self.assertEqual(result.returncode, 0, result.stderr)
                waves = [c[3] for c in calls if c[3]['kind'] == 'trace']
                self.assertTrue(waves)
                self.assertTrue(all(p['applied'] and not p['options'] for p in waves))
                self.assertEqual(any(c[3]['component'] == 'world' for c in calls), spectator)
                self.assertEqual(any('WORLD_ONLY' in json.dumps(c[3]) for c in calls), spectator)

    def test_exact_display_does_not_call_model_again_or_select(self):
        with mock_server() as (url, calls):
            result = self.cli(url, input_text='s\ns\n'+INPUT)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('thought("left", "ALICE_ONLY")', result.stdout)
            self.assertEqual(len([c for c in calls if c[3]['kind'] == 'decision' and c[3]['component'] == 'alice' and len(c[3]['options']) == 2]), 1)

    def test_quit_mid_round_has_no_committed_trace_of_aborted_actions(self):
        with mock_server() as (url, calls):
            result = self.cli(url, mode='trace', input_text='2\n1\nq\n')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(any(c[3]['kind'] == 'decision' for c in calls))
            self.assertFalse(any(c[3]['kind'] == 'trace' for c in calls))
            self.assertFalse(any('game_over(' in json.dumps(c[3]) for c in calls))

    def test_bad_endpoint_override_does_not_send_key(self):
        with mock_server() as (url, calls), mock_server() as (other, other_calls):
            result = self.cli(url, extra=('--llm-base-url', other))
            self.assertEqual(result.returncode, 2)
            self.assertIn('endpoint override requires credentials', result.stderr)
            self.assertNotIn('mock-key', result.stderr)
            self.assertFalse(calls or other_calls)


@unittest.skipUnless(HAS_HTTPX, 'install requirements-llm.txt to run game E2E tests')
class ScenarioEndToEndTests(unittest.TestCase):
    def run_scenario(self, args, url, *, inputs='', mode='round'):
        env = {k: v for k, v in os.environ.items() if not k.startswith('PETRELL_')}
        env.update(PETRELL_PRESENTATION='llm', PETRELL_LLM_MODEL='mock', PETRELL_LLM_BASE_URL=url,
                   PETRELL_LLM_RETRIES='0', PETRELL_PRESENTATION_MODE=mode, PYTHONPATH=str(ROOT))
        with TemporaryDirectory() as tmp:
            conf = Path(tmp) / 'empty.json'
            conf.write_text('{}', encoding='utf-8')
            return subprocess.run([sys.executable, '-m', *args, '--conf', str(conf)], cwd=ROOT, env=env,
                                  input=inputs, text=True, capture_output=True, timeout=60)

    def test_observatory_numbered_replay_over_http(self):
        root = ROOT / 'examples' / 'observatory'
        inputs = (root / 'runthroughs' / 'cooperative.txt').read_text(encoding='utf-8')
        with mock_server() as (url, calls):
            result = self.run_scenario(['petrell', '--world', str(root/'world.pmr'), '--brain', str(root/'brain.pmr')],
                                       url, inputs=inputs, mode='decision')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('No available actions.', result.stdout)
            self.assertNotIn('LLM presentation unavailable', result.stdout)
            for name in ('alice', 'bob'):
                final = [c[3] for c in calls if c[3]['component'] == name and c[3]['kind'] == 'round'][-1]
                self.assertIn({'atom': 'game_over("alice")', 'count': '1'}, final['state'])
            self.assertFalse(any(c[3]['component'] == 'world' for c in calls))

    def test_melee_replay_over_http(self):
        with mock_server() as (url, calls):
            result = self.run_scenario(['examples.melee', '--replay'], url)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Winner: fighter', result.stdout)
            self.assertNotIn('LLM presentation unavailable', result.stdout)
            menus = [c[3] for c in calls if c[3]['kind'] == 'menu']
            # All 104 choices retain their original ordering; the mock reverses labels.
            self.assertEqual(len(menus), 104)
            self.assertEqual(len({p['component'] for p in menus}), 8)

    def test_bridge_grouped_menus_and_named_replay_over_http(self):
        with mock_server() as (url, calls):
            result = self.run_scenario(['examples.bridge', '--replay', 'capture'], url)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Winner: east (capture)', result.stdout)
            self.assertNotIn('LLM presentation unavailable', result.stdout)
            menus = [c[3] for c in calls if c[3]['kind'] == 'menu']
            self.assertEqual(len(menus), 70)
            for menu in menus:
                # The dedicated interface displays only one squad/leader's options.
                actors = {parse(o['produces'][0] + '.').facts[0].args[3] for o in menu['options']}
                self.assertEqual(len(actors), 1)
                self.assertTrue(next(iter(actors)).startswith(menu['component']+'_'))
                self.assertEqual([o['id'] for o in menu['options']], list(range(1, len(menu['options'])+1)))
            for name in ('east', 'west'):
                final = [c[3] for c in calls if c[3]['component'] == name and c[3]['kind'] == 'round'][-1]
                self.assertIn({'atom': 'game_over("east", "capture")', 'count': '1'}, final['state'])
