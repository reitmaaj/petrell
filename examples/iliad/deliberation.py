"""Persistent portfolios and explicit tradeoffs between concurrent purposes.

The portfolio is private policy state. World effects remain PMR transitions.
"""
from dataclasses import dataclass

@dataclass(frozen=True)
class Tradeoff:
    purpose: str
    target: str
    strength: int
    gain: float

def identity(p):
    return p.name,p.target

class Portfolio:
    def __init__(self):
        self.commitments = {}

    def revise(self, actor, available):
        # Retain identity across changes of strength; remove completed or
        # impossible purposes when the domain no longer generates them.
        old = self.commitments.get(actor,{})
        current = {identity(p):p for p in available}
        self.commitments[actor] = current
        return tuple(sorted(current.values(),key=lambda p:(-p.strength,identity(p))))

def evaluate(actor, portfolio, before, after, progress):
    return tuple(Tradeoff(p.name,p.target,p.strength,
                          progress(p,actor,after)-progress(p,actor,before))
                 for p in portfolio)

def utility(tradeoffs, loss_multiplier=1.25):
    # Loss aversion is explicit and adjustable. Normalize by number of
    # commitments only through the total weight, not action multiplicity.
    total = sum(t.strength for t in tradeoffs)
    if not total:
        return 0.0
    return sum(t.strength*t.gain*(loss_multiplier if t.gain<0 else 1)
               for t in tradeoffs)/total

def conflict(tradeoffs):
    return any(t.gain>0 for t in tradeoffs) and any(t.gain<0 for t in tradeoffs)
