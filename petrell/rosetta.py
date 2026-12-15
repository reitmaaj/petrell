"""Information-acquisition mechanics using Rosetta's native closure.

The immutable game state records explicitly acquired information names,
not concrete values, resources, or mutable propositions. The adapter's
generic acquisition rules do not extend Rosetta's axioms.
"""
import json
from pathlib import Path
from .mechanics import MechanicsError, digest, strings, envelope, unpack, play, dependency_identity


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


def load(path):
    path = Path(path)
    spec = json.loads(path.read_text(encoding="utf-8"))
    return Engine((path.parent / spec["theory"]).read_text(encoding="utf-8"), spec)


if __name__ == "__main__":
    raise SystemExit(play(load))
