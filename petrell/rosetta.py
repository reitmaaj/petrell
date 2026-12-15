"""Information-acquisition mechanics using Rosetta's native closure.

The immutable game state records explicitly acquired information names,
not concrete values, resources, or mutable propositions. The adapter's
generic acquisition rules do not extend Rosetta's axioms.
"""
import json
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from .mechanics import Inconclusive, MechanicsError, digest, strings, envelope, unpack, play, dependency_identity


def _dependency():
    try:
        import rosetta as core
        import rosetta_parser as parser
        import rosetta_source as source
    except ImportError as exc:
        raise MechanicsError("Rosetta unavailable; put its checkout on PYTHONPATH") from exc
    return core, parser, source


class Engine:
    def __init__(self, theory, spec):
        core, parser, source = _dependency()
        self.resolved = source.resolve_program(parser.parse(theory))
        self.diagram = self.resolved.diagram
        self.actor = spec["actor"]
        if not isinstance(self.actor, str) or not self.actor:
            raise MechanicsError("actor must be a nonempty string")
        self.initial = self._group(spec["initial"])
        self.goal = self._group(spec["goal"])
        if not self.goal:
            raise MechanicsError("goal must contain information")
        self.actions = {}
        for rule in spec["actions"]:
            name = rule["id"]
            strings([name], "action ID")
            if name in self.actions:
                raise MechanicsError("duplicate action ID")
            requires = self._group(rule["requires"])
            grants = self._group(rule["grants"])
            if not grants:
                raise MechanicsError("action must grant information")
            self.actions[name] = (requires, grants)
        self.identity = "rosetta-acquisition-v1:" + digest([
            theory, spec, dependency_identity(core, parser, source)])

    def _group(self, names):
        return self.resolved.grouping(strings(names, "grouping"))

    def initialize(self):
        return self.initial

    def turn(self, state):
        return None if self.diagram.reconstructs(state, self.goal) else self.actor

    def observe(self, state, actor):
        if actor != self.actor:
            raise MechanicsError("unknown observer")
        return {"acquired": sorted(state),
                "reconstructible": sorted(self.diagram.closure(state)),
                "goal_established": self.turn(state) is None}

    def decisions(self, state, actor):
        if self.turn(state) != actor or actor is None:
            return ()
        known = self.diagram.closure(state)
        return tuple(name for name, (requires, grants) in sorted(self.actions.items())
                     if requires <= known and not grants <= known)

    def advance(self, state, actor, decision):
        if decision not in self.decisions(state, actor):
            raise MechanicsError("inadmissible acquisition")
        return state | self.actions[decision][1]

    def snapshot(self, state):
        return envelope(self, sorted(state))

    def restore(self, snapshot):
        # Snapshots are trusted persistence, not untrusted player commands.
        state = self._group(unpack(self, snapshot))
        if not self.initial <= state:
            raise MechanicsError("snapshot lacks initial information")
        return state


@dataclass(frozen=True)
class NetworkState:
    groups: tuple
    tick: int = 0


class NetworkEngine:
    """Fixed public activation schedule; independent private information sets.

    Transfer is non-consuming. Menu availability never depends on a recipient's
    hidden knowledge. A fixed horizon prevents private goal attainment from
    leaking through scheduling or global termination.
    """
    def __init__(self, theory, spec):
        core, parser, source = _dependency()
        self.resolved = source.resolve_program(parser.parse(theory))
        self.diagram = self.resolved.diagram
        self.actors = strings(spec["actors"], "actors")
        if not self.actors:
            raise MechanicsError("at least one actor is required")
        self.horizon = spec["turns"]
        if type(self.horizon) is not int or self.horizon <= 0:
            raise MechanicsError("turns must be a positive integer")
        if set(spec["initial"]) != set(self.actors) or set(spec["goals"]) != set(self.actors):
            raise MechanicsError("initial and goals must cover exactly the actors")
        self.initial = tuple(self._group(spec["initial"][a]) for a in self.actors)
        self.goals = tuple(self._group(spec["goals"][a]) for a in self.actors)
        self.rules = {}
        for rule in spec["actions"]:
            name, actor = rule["id"], rule["actor"]
            strings([name], "action ID")
            if name in self.rules or name == "pass" or actor not in self.actors:
                raise MechanicsError("invalid or duplicate action")
            requires = self._group(rule["requires"])
            grants = self._group(rule["grants"])
            recipient = rule.get("recipient")
            if not grants:
                raise MechanicsError("empty grant")
            if recipient is not None:
                if recipient not in self.actors or recipient == actor:
                    raise MechanicsError("invalid recipient")
                # The sender must reconstruct every transmitted atom.
                requires = requires | grants
            self.rules[name] = (actor, requires, grants, recipient)
        self.identity = "rosetta-network-v1:" + digest([
            theory, spec, dependency_identity(core, parser, source)])

    def _group(self, names):
        return self.resolved.grouping(strings(names, "grouping"))

    def _index(self, actor):
        if actor not in self.actors:
            raise MechanicsError("unknown observer")
        return self.actors.index(actor)

    def initialize(self):
        return NetworkState(self.initial)

    def turn(self, state):
        return None if state.tick >= self.horizon else self.actors[state.tick % len(self.actors)]

    def observe(self, state, actor):
        i = self._index(actor)
        known = self.diagram.closure(state.groups[i])
        return {"tick": state.tick, "acquired": sorted(state.groups[i]),
                "reconstructible": sorted(known), "goal_established": self.goals[i] <= known}

    def decisions(self, state, actor):
        if actor is None or self.turn(state) != actor:
            return ()
        known = self.diagram.closure(state.groups[self._index(actor)])
        # Sending an already-known item is legal even if the recipient has it.
        return ("pass",) + tuple(name for name, (owner, req, grants, recipient)
            in sorted(self.rules.items()) if owner == actor and req <= known
            and (recipient is not None or not grants <= known))

    def advance(self, state, actor, decision):
        if decision not in self.decisions(state, actor):
            raise MechanicsError("inadmissible acquisition or transfer")
        groups = list(state.groups)
        if decision != "pass":
            _, _, grants, recipient = self.rules[decision]
            i = self._index(recipient if recipient is not None else actor)
            groups[i] = groups[i] | grants
        return NetworkState(tuple(groups), state.tick + 1)

    def snapshot(self, state):
        return envelope(self, {"groups": [sorted(g) for g in state.groups],
                               "tick": state.tick})

    def restore(self, snapshot):
        data = unpack(self, snapshot)
        if not isinstance(data, dict) or set(data) != {"groups", "tick"}:
            raise MechanicsError("invalid network snapshot")
        tick, groups = data["tick"], data["groups"]
        if (type(tick) is not int or not 0 <= tick <= self.horizon or
                not isinstance(groups, list) or len(groups) != len(self.actors)):
            raise MechanicsError("invalid network snapshot")
        groups = tuple(self._group(g) for g in groups)
        if any(not a <= b for a, b in zip(self.initial, groups)):
            raise MechanicsError("snapshot lacks initial information")
        return NetworkState(groups, tick)

    def residuals(self, state, actor, *, max_candidates=16):
        """Native minimal residuals of the goal relative to own knowledge.

        Restrict the source to known union goal. These are exact residuals
        within that information class, not all possible external clues.
        """
        i = self._index(actor)
        known = self.diagram.closure(state.groups[i])
        source = known | self.goals[i]
        if len(self.diagram.closure(source) - known) > max_candidates:
            raise Inconclusive("residual candidate budget exhausted")
        return self.diagram.minimal_residuals(source, known)

    def plan(self, state, actor, *, max_states=10000, max_residual_candidates=16):
        """Shortest own-acquisition plan under declared rules; no hidden inputs.

        Does not speculate about other players or assume future messages.
        Residuals order equal-depth alternatives but never prune a valid path.
        If residual enumeration exceeds its bound, use ordinary BFS instead.
        None means no plan in this finite local model, not semantic impossibility.
        """
        if type(max_states) is not int or max_states <= 0:
            raise MechanicsError("max_states must be positive")
        i = self._index(actor)
        start = self.diagram.closure(state.groups[i])
        goal = self.goals[i]
        if type(max_residual_candidates) is not int or max_residual_candidates < 0:
            raise MechanicsError("max_residual_candidates must be nonnegative")
        try:
            residuals = self.residuals(state, actor, max_candidates=max_residual_candidates)
        except Inconclusive:
            residuals = ()

        def distance(known):
            return min((len(r - known) for r in residuals), default=0)

        rules = [(name, req, grants) for name, (owner, req, grants, recipient)
                 in sorted(self.rules.items()) if owner == actor and recipient is None]
        queue = deque([(start, ())])
        seen = {start}
        # Number of remaining own activations on the public schedule.
        first = state.tick + (i - state.tick) % len(self.actors)
        turns = max(0, (self.horizon - 1 - first) // len(self.actors) + 1)
        while queue:
            known, path = queue.popleft()
            if goal <= known:
                return path
            if len(path) >= turns:
                continue
            children = []
            for name, req, grants in rules:
                if req <= known and not grants <= known:
                    nxt = self.diagram.closure(known | grants)
                    if nxt not in seen:
                        children.append((distance(nxt), name, nxt))
            for _, name, nxt in sorted(children, key=lambda x: (x[0], x[1])):
                if nxt in seen:
                    continue
                if len(seen) >= max_states:
                    raise Inconclusive("planning state budget exhausted")
                seen.add(nxt)
                queue.append((nxt, path + (name,)))
        return None


def load(path):
    path = Path(path)
    spec = json.loads(path.read_text(encoding="utf-8"))
    if "contracts" in spec:
        from .rosetta_realized import load as load_realized
        return load_realized(path)
    engine = NetworkEngine if "actors" in spec else Engine
    return engine((path.parent / spec["theory"]).read_text(encoding="utf-8"), spec)


if __name__ == "__main__":
    raise SystemExit(play(load))
