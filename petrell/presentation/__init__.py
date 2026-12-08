"""Optional presentation and shared LLM transport."""
from importlib import import_module

_exports = {
    **dict.fromkeys("Config ConfigError LLMConfig PresentationConfig load_config".split(), "config"),
    **dict.fromkeys("Frame Label Rendering SymbolicPresenter make_frame".split(), "frame"),
    **dict.fromkeys("HTTPModel ModelError".split(), "http"),
    "LLMPresenter": "presenter",
    "PresentationSession": "session",
}
__all__ = list(_exports)

def __getattr__(name):
    if name not in _exports:
        raise AttributeError(name)
    value = getattr(import_module("." + _exports[name], __name__), name)
    globals()[name] = value
    return value
