"""Opt-in categorical game backend; the PMR backend remains independent."""
from .schema import SpecificationError, compile_specification

__all__ = ["SpecificationError", "compile_specification", "Game", "InvalidTransition"]


def __getattr__(name):
    # The declarative compiler remains importable without the native module.
    if name in ("Game", "InvalidTransition"):
        from .game import Game, InvalidTransition
        return {"Game": Game, "InvalidTransition": InvalidTransition}[name]
    raise AttributeError(name)
