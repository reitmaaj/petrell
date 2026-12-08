"""Resource-level provenance for committed PMR transitions.

A dependency records the producer of a consumed token, not a proof of
counterfactual causation. Initial resources have producer zero.
"""
from collections import defaultdict, deque, Counter

class Provenance:
    def __init__(self, state):
        self.tokens = defaultdict(deque)
        for atom, count in state.items():
            self.tokens[atom].extend([0] * count)
        self.parents = {}
        self.events = {}

    def record(self, number, transition, event=None):
        if number in self.parents:
            raise ValueError("duplicate transition number")
        need = Counter(transition.lhs)
        if any(len(self.tokens[a]) < n for a,n in need.items()):
            raise ValueError("provenance resource underflow")
        parents = set()
        # Preserve origins of unchanged resources. A read/restore still
        # depends on the token but does not become its new producer.
        output = Counter(transition.rhs)
        for atom, count in need.items():
            for _ in range(count):
                origin = self.tokens[atom].popleft()
                if origin:
                    parents.add(origin)
                if output[atom]:
                    output[atom] -= 1
                    self.tokens[atom].append(origin)
        for atom,count in output.items():
            self.tokens[atom].extend([number]*count)
        self.parents[number] = tuple(sorted(parents))
        if event is not None:
            self.events[number] = event

    def ancestors(self, number):
        found = set()
        pending = list(self.parents[number])
        while pending:
            n = pending.pop()
            if n not in found:
                found.add(n)
                pending.extend(self.parents[n])
        return tuple(sorted(found))
