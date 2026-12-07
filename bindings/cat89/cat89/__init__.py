"""Small, representation-neutral Python wrappers for libcat89."""
from .core import (Category, Object, Morphism, FinSet, FreeCategory,
                   SpanCategory, PredicateDoctrine, NativeError,
                   DomainError, NotSupported, BudgetExhausted)

__all__ = ["Category", "Object", "Morphism", "FinSet", "FreeCategory",
           "SpanCategory", "PredicateDoctrine", "NativeError", "DomainError",
           "NotSupported", "BudgetExhausted"]
