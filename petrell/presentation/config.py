"""Configuration for the optional natural-language presentation layer."""
from dataclasses import dataclass, field, fields
import ipaddress
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


class ConfigError(ValueError):
    pass


def strict_json(data):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError('duplicate JSON key')
            result[k] = v
        return result

    def constant(value):
        raise ValueError('nonfinite JSON value')

    return json.loads(data, object_pairs_hook=pairs, parse_constant=constant)


def normalize_url(value):
    if type(value) is not str or not value or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value):
        raise ConfigError('invalid LLM base_url')
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port
        if (url.scheme not in ('http', 'https') or not host or url.username is not None
                or url.password is not None or url.query or url.fragment or '?' in value or '#' in value
                or '\\' in value or '%' in url.netloc):
            raise ValueError
        if url.scheme == 'http':
            try:
                local = ipaddress.ip_address(host).is_loopback
            except ValueError:
                local = host == 'localhost'
            if not local:
                raise ConfigError('LLM HTTP is permitted only on loopback; use HTTPS')
        if port is not None and not 1 <= port <= 65535:
            raise ValueError
        authority = '[' + host + ']' if ':' in host else host
        if port is not None and port != (443 if url.scheme == 'https' else 80):
            authority += ':' + str(port)
        return urlunsplit((url.scheme, authority, url.path.rstrip('/'), '', ''))
    except ConfigError:
        raise
    except (ValueError, UnicodeError) as exc:
        raise ConfigError('invalid LLM base_url') from exc


def _string(name, value, *, empty=False, limit=4096):
    if (type(value) is not str or (not empty and not value.strip()) or len(value) > limit
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ConfigError('invalid ' + name)
    try:
        value.encode('utf-8')
    except UnicodeError as exc:
        raise ConfigError('invalid ' + name) from exc


def _integer(name, value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ConfigError('invalid ' + name)


@dataclass(frozen=True)
class LLMConfig:
    base_url: str = 'https://api.openai.com/v1'
    api_key: str = field(default='', repr=False)
    model: str = ''
    timeout: float = 30.0
    max_output_tokens: int = 4096
    retries: int = 1
    max_request_bytes: int = 65536
    max_response_bytes: int = 262144
    max_chunks: int = 32
    max_options_per_request: int = 48
    json_mode: bool = True
    token_parameter: str = 'max_tokens'

    def __post_init__(self):
        object.__setattr__(self, 'base_url', normalize_url(self.base_url))
        _string('model', self.model, empty=True, limit=256)
        _string('api_key', self.api_key, empty=True)
        if self.api_key and (not self.api_key.isascii() or any(c.isspace() for c in self.api_key)):
            raise ConfigError('invalid api_key')
        if type(self.timeout) not in (int, float) or not 0 < self.timeout <= 300 or not math.isfinite(self.timeout):
            raise ConfigError('invalid timeout')
        _integer('max_output_tokens', self.max_output_tokens, 1, 32768)
        _integer('retries', self.retries, 0, 3)
        _integer('max_request_bytes', self.max_request_bytes, 1024, 4*1024*1024)
        _integer('max_response_bytes', self.max_response_bytes, 256, 4*1024*1024)
        _integer('max_chunks', self.max_chunks, 1, 256)
        _integer('max_options_per_request', self.max_options_per_request, 1, 1024)
        if type(self.json_mode) is not bool:
            raise ConfigError('invalid json_mode')
        if self.token_parameter not in ('max_tokens', 'max_completion_tokens'):
            raise ConfigError('invalid token_parameter')


@dataclass(frozen=True)
class PresentationConfig:
    backend: str = 'symbolic'
    mode: str = 'decision'
    language: str = 'English'
    style: str = 'concise narrative'
    cache: bool = True
    cache_entries: int = 128
    spectator: bool = False
    show_symbolic: bool = False

    def __post_init__(self):
        if self.backend not in ('symbolic', 'llm') or self.mode not in ('round', 'decision', 'trace'):
            raise ConfigError('invalid presentation backend or mode')
        _string('language', self.language, limit=128)
        _string('style', self.style, limit=1024)
        for name in ('cache', 'spectator', 'show_symbolic'):
            if type(getattr(self, name)) is not bool:
                raise ConfigError('invalid ' + name)
        _integer('cache_entries', self.cache_entries, 0, 1024)


@dataclass(frozen=True)
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    presentation: PresentationConfig = field(default_factory=PresentationConfig)

    def __post_init__(self):
        if self.presentation.backend == 'llm' and not self.llm.model.strip():
            raise ConfigError('LLM presentation requires a model name')


def read_bounded(path, limit):
    with Path(path).open('rb') as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ConfigError('configuration or context file too large')
    return data.decode('utf-8')


def _section(doc, name, cls):
    value = doc.get(name, {})
    if type(value) is not dict or set(value) - {f.name for f in fields(cls)}:
        raise ConfigError('invalid configuration section: ' + name)
    return dict(value)


def _environment(cls, prefix, env):
    result = {}
    default = cls()
    for f in fields(cls):
        name = prefix + f.name.upper()
        if name not in env:
            continue
        value = env[name]
        example = getattr(default, f.name)
        try:
            if type(example) is bool:
                value = {'true': True, 'false': False, '1': True, '0': False}[value.lower()]
            elif type(example) is int:
                value = int(value)
            elif type(example) is float:
                value = float(value)
        except (ValueError, KeyError) as exc:
            raise ConfigError('invalid environment setting: ' + name) from exc
        result[f.name] = value
    return result


def load_config(path=None, *, env=None, llm_overrides=None, presentation_overrides=None):
    """CLI > environment > file > defaults. Bind credentials to their source URL."""
    env = os.environ if env is None else env
    file = Path('conf.json') if path is None else Path(path)
    doc = {}
    if path is not None or file.exists():
        try:
            doc = strict_json(read_bounded(file, 65536))
        except (OSError, ValueError, UnicodeError, RecursionError) as exc:
            raise ConfigError('cannot read configuration file') from exc
    if type(doc) is not dict or set(doc) - {'llm', 'presentation'}:
        raise ConfigError('configuration must contain llm and/or presentation objects')
    llm = _section(doc, 'llm', LLMConfig)
    presentation = _section(doc, 'presentation', PresentationConfig)
    env_llm = _environment(LLMConfig, 'PETRELL_LLM_', env)
    env_presentation = _environment(PresentationConfig, 'PETRELL_PRESENTATION_', env)
    # PETRELL_PRESENTATION is the concise alias for backend.
    if 'PETRELL_PRESENTATION' in env:
        env_presentation['backend'] = env['PETRELL_PRESENTATION']
    cli = {k: v for k, v in (llm_overrides or {}).items() if v is not None}
    if 'api_key' in cli:
        raise ConfigError('use environment or configuration file for API credentials')
    file_url = normalize_url(llm.get('base_url', LLMConfig.base_url))
    env_url = normalize_url(env_llm.get('base_url', file_url))
    final_url = normalize_url(cli.get('base_url', env_url))
    key = env_llm.get('api_key', llm.get('api_key', ''))
    key_url = env_url if 'api_key' in env_llm else file_url
    if key and key_url != final_url:
        raise ConfigError('endpoint override requires credentials explicitly configured for that endpoint')
    llm.update(env_llm)
    llm.update(cli)
    llm['base_url'] = final_url
    presentation.update(env_presentation)
    presentation.update({k: v for k, v in (presentation_overrides or {}).items() if v is not None})
    try:
        return Config(LLMConfig(**llm), PresentationConfig(**presentation))
    except TypeError as exc:
        raise ConfigError('unknown configuration setting') from exc
