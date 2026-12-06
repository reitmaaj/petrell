"""Configuration precedence, endpoint/secret safety and malformed input."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from petrell.presentation import Config, ConfigError, LLMConfig, PresentationConfig, load_config
from petrell.presentation.config import normalize_url, strict_json


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'conf.json'

    def write(self, data):
        self.path.write_text(json.dumps(data), encoding='utf-8')
        return self.path

    def test_defaults_are_offline(self):
        cfg = Config()
        self.assertEqual(cfg.presentation.backend, 'symbolic')
        self.assertEqual(cfg.presentation.mode, 'decision')
        self.assertFalse(cfg.presentation.spectator)
        self.assertEqual(cfg.llm.base_url, 'https://api.openai.com/v1')
        self.assertEqual(cfg.llm.api_key, '')

    def test_config_example_is_valid(self):
        path = Path(__file__).resolve().parents[1] / 'conf.example.json'
        cfg = load_config(path, env={})
        self.assertEqual(cfg.presentation.backend, 'symbolic')

    def test_file_only(self):
        p = self.write({'llm': {'base_url': 'https://example.test/v1/', 'api_key': 'file-key', 'model': 'm'},
                        'presentation': {'backend': 'llm', 'language': 'Finnish', 'mode': 'round'}})
        cfg = load_config(p, env={})
        self.assertEqual(cfg.llm.base_url, 'https://example.test/v1')
        self.assertEqual(cfg.llm.api_key, 'file-key')
        self.assertEqual(cfg.presentation.language, 'Finnish')
        self.assertEqual(cfg.presentation.mode, 'round')
        self.assertNotIn('file-key', repr(cfg))

    def test_precedence_and_independent_fields(self):
        p = self.write({'llm': {'model': 'file', 'timeout': 15, 'api_key': 'file-key'},
                        'presentation': {'backend': 'llm', 'language': 'Finnish', 'mode': 'round'}})
        env = {'PETRELL_LLM_MODEL': 'env', 'PETRELL_LLM_API_KEY': 'env-key',
               'PETRELL_LLM_TIMEOUT': '12.5', 'PETRELL_LLM_MAX_CHUNKS': '7',
               'PETRELL_PRESENTATION_MODE': 'decision', 'PETRELL_PRESENTATION_CACHE': 'false'}
        cfg = load_config(p, env=env, llm_overrides={'model': 'cli', 'timeout': None},
                          presentation_overrides={'mode': 'trace', 'spectator': True})
        self.assertEqual((cfg.llm.model, cfg.llm.api_key, cfg.llm.timeout, cfg.llm.max_chunks), ('cli', 'env-key', 12.5, 7))
        self.assertEqual((cfg.presentation.language, cfg.presentation.mode), ('Finnish', 'trace'))
        self.assertTrue(cfg.presentation.spectator)
        self.assertFalse(cfg.presentation.cache)

    def test_env_only_with_no_default_file(self):
        from unittest.mock import patch
        with patch('petrell.presentation.config.Path.exists', return_value=False):
            cfg = load_config(env={'PETRELL_PRESENTATION': 'llm', 'PETRELL_LLM_MODEL': 'local',
                                   'PETRELL_LLM_BASE_URL': 'http://127.0.0.1:8080/v1'})
        self.assertEqual(cfg.llm.model, 'local')
        self.assertEqual(cfg.presentation.backend, 'llm')

    def test_env_can_disable_file_key_for_local_provider(self):
        p = self.write({'llm': {'api_key': 'old', 'model': 'm'}})
        cfg = load_config(p, env={'PETRELL_LLM_BASE_URL': 'http://localhost:8000/v1', 'PETRELL_LLM_API_KEY': ''})
        self.assertEqual(cfg.llm.api_key, '')
        self.assertEqual(cfg.llm.base_url, 'http://localhost:8000/v1')

    def test_file_credentials_cannot_follow_endpoint_override(self):
        p = self.write({'llm': {'api_key': 'secret-file-key', 'model': 'm'}})
        for env, cli in (({'PETRELL_LLM_BASE_URL': 'https://other.test/v1'}, {}),
                         ({}, {'base_url': 'https://other.test/v1'}),
                         ({}, {'base_url': 'https://api.openai.com/other'})):
            with self.subTest(env=env, cli=cli), self.assertRaises(ConfigError) as err:
                load_config(p, env=env, llm_overrides=cli)
            self.assertNotIn('secret-file-key', str(err.exception))

    def test_explicit_environment_credentials_can_override_file_endpoint(self):
        p = self.write({'llm': {'base_url': 'https://file.test/v1', 'api_key': 'file-key', 'model': 'm'}})
        cfg = load_config(p, env={'PETRELL_LLM_BASE_URL': 'https://env.test/v1', 'PETRELL_LLM_API_KEY': 'env-key'})
        self.assertEqual((cfg.llm.base_url, cfg.llm.api_key), ('https://env.test/v1', 'env-key'))
        with self.assertRaises(ConfigError):
            load_config(p, env={'PETRELL_LLM_BASE_URL': 'https://env.test/v1', 'PETRELL_LLM_API_KEY': 'env-key'},
                        llm_overrides={'base_url': 'https://cli.test/v1'})

    def test_normalized_equivalent_endpoint_is_allowed(self):
        p = self.write({'llm': {'base_url': 'https://EXAMPLE.test:443/v1/', 'api_key': 'key'}})
        cfg = load_config(p, env={}, llm_overrides={'base_url': 'https://example.test/v1'})
        self.assertEqual(cfg.llm.api_key, 'key')

    def test_cli_secrets_not_supported(self):
        p = self.write({})
        with self.assertRaises(ConfigError):
            load_config(p, env={}, llm_overrides={'api_key': 'secret'})

    def test_endpoint_rules(self):
        good = {'https://EXAMPLE.org:443/v1/': 'https://example.org/v1',
                'http://127.0.0.2:1234/v1': 'http://127.0.0.2:1234/v1',
                'http://[::1]:8000/v1/': 'http://[::1]:8000/v1',
                'http://localhost:80/': 'http://localhost'}
        for value, expected in good.items():
            self.assertEqual(normalize_url(value), expected)
        bad = ('', 'api.example.com', 'ftp://host/x', 'https://', 'http://remote.test/v1',
               'http://localhost.evil.test/v1', 'https://user:pass@host/v1', 'https://host/v1?key=x',
               'https://host/v1#x', 'https://host:99999/v1', 'https://host:bad', 'https://host\n/v1',
               'https://host\\@other/v1', 'https://host/%20 x', 'https://%65xample.test/v1')
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ConfigError):
                normalize_url(value)

    def test_invalid_llm_settings(self):
        cases = ({'timeout': 0}, {'timeout': float('nan')}, {'timeout': float('inf')}, {'timeout': True},
                 {'timeout': 301}, {'retries': -1}, {'retries': 4}, {'retries': False},
                 {'max_output_tokens': 0}, {'max_output_tokens': 4096.0}, {'max_request_bytes': 10},
                 {'max_response_bytes': 0}, {'max_chunks': 0}, {'max_options_per_request': 0},
                 {'json_mode': 1}, {'token_parameter': 'wrong'}, {'api_key': 'bad\nkey'},
                 {'api_key': 'bad key'}, {'api_key': 'é'}, {'api_key': None}, {'model': 3}, {'model': '\ud800'})
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ConfigError):
                LLMConfig(**kwargs)

    def test_invalid_presentation_settings_and_missing_model(self):
        for kwargs in ({'backend': 'bad'}, {'mode': 'bad'}, {'cache': 1}, {'cache_entries': -1},
                       {'spectator': 'true'}, {'show_symbolic': 0}, {'language': ''}, {'style': '\x1b'}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ConfigError):
                PresentationConfig(**kwargs)
        with self.assertRaises(ConfigError):
            Config(presentation=PresentationConfig(backend='llm'))

    def test_invalid_environment_values(self):
        p = self.write({})
        for env in ({'PETRELL_LLM_RETRIES': '1.0'}, {'PETRELL_LLM_TIMEOUT': 'nan'},
                    {'PETRELL_PRESENTATION_CACHE': 'yes'}, {'PETRELL_PRESENTATION': 'bad'}):
            with self.subTest(env=env), self.assertRaises(ConfigError):
                load_config(p, env=env)

    def test_bad_configuration_documents(self):
        for data in ('[]', '{', '{"api_key":"wrong"}', '{"llm":null}', '{"llm":{"unknown":1}}',
                     '{"presentation":[]}', '{"llm":{"timeout":NaN}}',
                     '{"llm":{"model":"a","model":"b"}}', '{"llm":{},"llm":{}}'):
            self.path.write_text(data)
            with self.subTest(data=data), self.assertRaises(ConfigError):
                load_config(self.path, env={})
        self.path.write_bytes(b'\xff')
        with self.assertRaises(ConfigError):
            load_config(self.path, env={})
        self.path.write_bytes(b' ' * 65537)
        with self.assertRaises(ConfigError):
            load_config(self.path, env={})
        self.path.unlink()
        with self.assertRaises(ConfigError):
            load_config(self.path, env={})
