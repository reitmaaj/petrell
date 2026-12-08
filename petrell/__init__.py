"""Petrell runtimes. Legacy PMR exports load only when requested."""
from importlib import import_module

_exports = {
    **dict.fromkeys("Atom Var Rule Horn Document Transition ParseError parse format_atom format_rule format_horn format_state format_document closure infer apply".split(), "pmr"),
    **dict.fromkeys("Game maximal_batch".split(), "game"),
    **dict.fromkeys("Component Network Policy parallel_policy".split(), "network"),
}
__all__ = list(_exports)

def __getattr__(name):
    if name not in _exports:
        raise AttributeError(name)
    value = getattr(import_module("." + _exports[name], __name__), name)
    globals()[name] = value
    return value
