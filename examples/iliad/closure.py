"""Read-only narrative closure and coherence diagnostics.

Weights are declared editorial parameters, not simulation rewards.
No character names or canonical milestone sequence enter the criterion.
"""
from dataclasses import dataclass

WEIGHTS = {"honour":5, "revenge":5, "burial":4, "grief":4,
           "sacred grievance":4, "danger":3, "ransom":3, "armour":3,
           "delegation":3, "embassy":2, "peace":3, "fate":3}
ANSWERED = frozenset(("resolved","denied","tragic","transformed","overtaken"))
TERMINAL = ANSWERED | frozenset(("transferred","abandoned","ended"))

@dataclass(frozen=True)
class Closure:
    event: int
    coverage: float
    principal_open: tuple
    episodes: int
    answered: int
    candidate: bool

def assess(dramatic, *, threshold=.8, principal_weight=4, minimum=12):
    """Yield a report at each prefix; no future information is used."""
    if not 0 <= threshold <= 1 or minimum < 1:
        raise ValueError("invalid closure parameters")
    ledger = {}
    last_principal_answer = 0
    for i,(changes,active) in enumerate(dramatic,1):
        for t in changes:
            identity = (t.key,t.opened)
            ledger[identity] = t
            if t.status in ANSWERED and WEIGHTS.get(t.key[0],1) >= principal_weight:
                last_principal_answer = i
        for t in active:
            ledger[(t.key,t.opened)] = t
        # A transferred condition remains in the history, but does not count
        # as an independently answerable question after its transfer.
        relevant = [t for t in ledger.values() if t.status != "transferred"]
        total = sum(WEIGHTS.get(t.key[0],1) for t in relevant)
        answered = [t for t in relevant if t.status in ANSWERED]
        coverage = sum(WEIGHTS.get(t.key[0],1) for t in answered)/total if total else 0
        principal = tuple(t.key for t in active if WEIGHTS.get(t.key[0],1) >= principal_weight)
        unknown = any(t.status in ("ended","abandoned") and WEIGHTS.get(t.key[0],1) >= principal_weight for t in relevant)
        candidate = (i >= minimum and len(relevant) >= 3 and not principal and
                     not unknown and coverage >= threshold and last_principal_answer == i)
        yield Closure(i,coverage,principal,len(relevant),len(answered),candidate)

def coherence(history, dramatic, trace):
    """Descriptive metrics, not a validated literary quality measure."""
    if not len(history) == len(dramatic) == len(trace):
        raise ValueError("incomplete observations")
    n = len(history)
    if any(p < 1 or p >= i for i,parents in enumerate(trace,1) for p in parents):
        raise ValueError("invalid provenance edge")
    developments = sum(bool(changes) for changes,_ in dramatic)
    resumed = sum(t.opened < i-1 and t.status != "opened"
                  for i,(changes,_) in enumerate(dramatic,1) for t in changes)
    linked = sum(bool(parents) for parents in trace)
    reports = list(assess(dramatic))
    return {"events":n, "thread_events":developments,
            "resumed_threads":resumed, "resource_linked_events":linked,
            "closure_candidates":[r.event for r in reports if r.candidate],
            "final_coverage":reports[-1].coverage if reports else 0.0}
