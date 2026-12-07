"""Generic activity grouping and fair selection, configured by PMR facts."""
from collections import defaultdict
from dataclasses import dataclass

@dataclass(frozen=True)
class ActivitySpec:
    keys: dict
    local: frozenset
    atomic: frozenset
    fallback: dict
    background: frozenset
    quantum: int

    @classmethod
    def from_state(cls, state):
        def rows(name):
            return [a.args for a in state if a.name == name and state[a]]
        return cls(
            {p:(kind,start,end,order) for p,kind,start,end,order in rows("activity_key")},
            frozenset(p for p, in rows("activity_local")),
            frozenset(p for p, in rows("activity_atomic")),
            dict(rows("activity_fallback")),
            frozenset(p for p, in rows("activity_background")),
            next(iter(rows("scheduler_quantum")),(8,))[0],
        )

def activity(t, decision, spec):
    actor,verb,target = decision(t)
    for a in (*t.lhs,*t.rhs):
        if a.name in spec.keys:
            kind,start,end,order = spec.keys[a.name]
            args = a.args[start:end]
            return (kind,*(sorted(args) if order=="unordered" else args))
    return (spec.fallback[verb],) if verb in spec.fallback else ("initiative",actor,verb)

class Scheduler:
    def __init__(self, spec):
        self.spec = spec
        self.quantum = spec.quantum
        self.age = defaultdict(int)
        self.current = None
        self.steps = 0

    def options(self, options, decision):
        groups = defaultdict(list)
        for t in options:
            groups[activity(t,decision,self.spec)].append(t)
        if not groups:
            return ()
        for key in tuple(self.age):
            if key not in groups:
                del self.age[key]
        for key in groups:
            self.age[key] += 1
        local = {k:v for k,v in groups.items()
                 if any(any(a.name in self.spec.local for a in t.lhs) for t in v)}
        # A bounded encounter is one local interval of simulated time.
        # Never preempt its enabled continuation merely because a scheduling
        # quantum elapsed. Actual interruption rules remain in the menu.
        if self.current in local:
            current = local[self.current]
            continuation = [t for t in current
                            if any(a.name in self.spec.atomic for a in t.lhs)]
            if continuation:
                return tuple(continuation)
            if self.steps < self.quantum:
                return tuple(current)
        candidates = local or groups
        # After a quantum, allow an old eligible initiative to compete.
        if self.steps >= self.quantum or not local:
            candidates = groups
        key = max(candidates,key=lambda k:(self.age[k],k[0] not in self.spec.background,k))
        return tuple(groups[key])

    def commit(self, transition, decision):
        key = activity(transition,decision,self.spec)
        self.steps = self.steps+1 if self.current==key else 1
        self.current = key
        self.age[key] = 0
