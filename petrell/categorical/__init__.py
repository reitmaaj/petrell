"""Opt-in categorical game backend; the PMR backend remains independent."""
from .schema import SpecificationError, compile_specification

__all__ = ["SpecificationError", "compile_specification"]
