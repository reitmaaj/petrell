"""Finite executable Rosetta contracts, independent of upstream internals.

Each contract has its own articulated context and a complete declared finite
joint domain. Rosetta establishes informational sufficiency; the finite
realization computes actual values. Game state mutation is a separate
atomic assignment of output values to named slots.
"""
from dataclasses import dataclass
import json
from pathlib import Path

from .finite_information import FiniteModel
from .mechanics import MechanicsError, digest, strings, envelope, unpack, play, dependency_identity
from .rosetta import _dependency


def equation(model, left, right):
    return tuple(sorted((model.grouping(left), model.grouping(right))))


@dataclass(frozen=True)
class State:
    values: tuple
    admitted: tuple


@dataclass(frozen=True)
class Rule:
    contract: str
    inputs: tuple
    outputs: tuple
    table: dict


class Contract:
    def __init__(self, core, parser, source, specification, theory):
        self.core = core
        self.model = FiniteModel(specification["columns"], specification["rows"])
        base = source.resolve_program(parser.parse(theory)).diagram
        if not base.squares <= set(self.model.columns):
            raise MechanicsError("theory contains information outside its finite model")
        lines = []
        for left, right in base.lines:
            eq = equation(self.model, tuple(left), tuple(right))
            if self.model.equivalent(*eq) is not None:
                raise MechanicsError("declared equation contradicts finite model")
            lines.append(eq)
        self.base = tuple(sorted(set(lines)))

    def diagram(self, extra=()):
        d = self.core.Diagram()
        for atom in self.model.columns:
            d.add_square(atom)
        for left, right in self.base + tuple(extra):
            d.declare(left, right)
        return d

    def checked_equation(self, left, right):
        eq = equation(self.model, left, right)
        if self.model.equivalent(*eq) is not None:
            raise MechanicsError("candidate equation refuted by finite model")
        return eq


class Engine:
    """Public finite state, declared active observer, declarative atomic assignments.

    Information availability is not the same as a concrete slot value.
    A contract can be used only when its input grouping reconstructs its
    output grouping and the supplied input tuple belongs to the modeled domain.
    """
    def __init__(self, spec, theories):
        core, parser, source = _dependency()
        self.actors = strings(spec["actors"] if "actors" in spec else [spec["actor"]], "actors")
        if not self.actors:
            raise MechanicsError("no actors")
        self.controller = spec.get("controller")
        self.slots = tuple(sorted(spec["domains"]))
        if not self.slots:
            raise MechanicsError("no state slots")
        strings(self.slots, "slots")
        self.domains = {name: frozenset(strings(spec["domains"][name], "slot domain"))
                        for name in self.slots}
        if any(not values for values in self.domains.values()):
            raise MechanicsError("empty slot domain")
        if self.controller is None:
            if len(self.actors) != 1:
                raise MechanicsError("multiple actors require a controller slot")
        elif (not isinstance(self.controller, str) or self.controller not in self.domains
              or not self.domains[self.controller] <= set(self.actors)):
            raise MechanicsError("controller domain must contain only declared actors")
        self.initial = self._values(spec["initial"])
        self.goal = self._partial_values(spec["goal"])
        if not self.goal:
            raise MechanicsError("empty terminal condition")
        self.contracts = {
            name: Contract(core, parser, source, description, theories[name])
            for name, description in sorted(spec["contracts"].items())}
        strings(tuple(self.contracts), "contracts")
        if not self.contracts:
            raise MechanicsError("no contracts")
        self.actions = {}
        for action in spec["actions"]:
            name, contract = action["id"], action["contract"]
            strings([name], "action ID")
            if name in self.actions or contract not in self.contracts:
                raise MechanicsError("invalid or duplicate action")
            c = self.contracts[contract]
            kind = action.get("kind", "transition")
            if kind == "admit":
                eq = c.checked_equation(action["left"], action["right"])
                self.actions[name] = (contract, eq)
            elif kind == "transition":
                inputs = self._bindings(c, action["inputs"])
                outputs = self._bindings(c, action["outputs"])
                if not outputs or len({slot for _, slot in outputs}) != len(outputs):
                    raise MechanicsError("empty or duplicate output assignment")
                table = c.model.realization(
                    [column for column, _ in inputs], [column for column, _ in outputs])
                self.actions[name] = Rule(contract, inputs, outputs, table)
            else:
                raise MechanicsError("unknown contract action kind")
        self.identity = "rosetta-realized-v1:" + digest([
            spec, theories, dependency_identity(core, parser, source)])

    def _partial_values(self, mapping):
        if not isinstance(mapping, dict) or not set(mapping) <= self.domains.keys():
            raise MechanicsError("unknown state slot")
        result = []
        for name, value in sorted(mapping.items()):
            if not isinstance(value, str) or value not in self.domains[name]:
                raise MechanicsError("value outside slot domain")
            result.append((name, value))
        return tuple(result)

    def _values(self, mapping):
        result = self._partial_values(mapping)
        if tuple(name for name, _ in result) != self.slots:
            raise MechanicsError("state must cover all slots")
        return tuple(value for _, value in result)

    def _bindings(self, contract, mapping):
        if not isinstance(mapping, dict):
            raise MechanicsError("bindings must be a mapping")
        result = tuple(sorted(mapping.items()))
        contract.model.grouping(tuple(mapping))
        for column, slot in result:
            if not isinstance(slot, str) or slot not in self.domains:
                raise MechanicsError("binding refers to unknown slot")
            i = contract.model.columns.index(column)
            if any(row[i] not in self.domains[slot] for row in contract.model.rows):
                raise MechanicsError("contract column exceeds slot domain")
        return result

    def initialize(self):
        return State(self.initial, ())

    def _diagram(self, state, contract):
        return self.contracts[contract].diagram(
            eq for name, eq in state.admitted if name == contract)

    def turn(self, state):
        values = dict(zip(self.slots, state.values))
        if all(values[k] == v for k, v in self.goal):
            return None
        return values[self.controller] if self.controller is not None else self.actors[0]

    def observe(self, state, actor):
        if actor not in self.actors:
            raise MechanicsError("unknown observer")
        return {"values": dict(zip(self.slots, state.values)),
                "admitted": state.admitted,
                "goal_established": self.turn(state) is None}

    def _lookup(self, state, rule):
        diagram = self._diagram(state, rule.contract)
        if not diagram.reconstructs([a for a, _ in rule.inputs],
                                    [a for a, _ in rule.outputs]):
            return None
        values = dict(zip(self.slots, state.values))
        return rule.table.get(tuple(values[slot] for _, slot in rule.inputs))

    def decisions(self, state, actor):
        if actor is None or self.turn(state) != actor:
            return ()
        result = []
        for name, action in sorted(self.actions.items()):
            if isinstance(action, Rule):
                allowed = self._lookup(state, action) is not None
            else:
                contract, eq = action
                allowed = not self._diagram(state, contract).equivalent(*eq)
            if allowed:
                result.append(name)
        return tuple(result)

    def advance(self, state, actor, decision):
        if decision not in self.decisions(state, actor):
            raise MechanicsError("inadmissible contract action")
        action = self.actions[decision]
        if not isinstance(action, Rule):
            contract, eq = action
            return self.admit_relation(state, contract, *eq)
        values = dict(zip(self.slots, state.values))
        result = self._lookup(state, action)
        # All assignments read one immutable pre-state. No ordering semantics.
        for (_, slot), value in zip(action.outputs, result):
            values[slot] = value
        return State(self._values(values), state.admitted)

    def discover(self, contract, target, candidates, *, max_subsets=10000):
        """Return exact candidate determinants, without admitting any equation."""
        if contract not in self.contracts:
            raise MechanicsError("unknown contract")
        return self.contracts[contract].model.minimal_determinants(
            target, candidates, max_subsets=max_subsets)

    def admit_relation(self, state, contract, left, right):
        """Administrative pure operation; caller owns publication and authority.

        A false candidate raises without mutation. Scope is the named finite
        model, not an unrestricted semantic assertion in upstream Rosetta.
        """
        if contract not in self.contracts:
            raise MechanicsError("unknown contract")
        eq = self.contracts[contract].checked_equation(left, right)
        if self._diagram(state, contract).equivalent(*eq):
            return state
        return State(state.values, tuple(sorted(set(state.admitted) | {(contract, eq)})))

    def snapshot(self, state):
        return envelope(self, {"values": dict(zip(self.slots, state.values)),
                               "admitted": [[name, [list(a), list(b)]]
                                            for name, (a, b) in state.admitted]})

    def restore(self, snapshot):
        data = unpack(self, snapshot)
        if not isinstance(data, dict) or set(data) != {"values", "admitted"}:
            raise MechanicsError("invalid realized snapshot")
        state = State(self._values(data["values"]), ())
        if not isinstance(data["admitted"], list):
            raise MechanicsError("invalid admission record")
        admitted = []
        for record in data["admitted"]:
            if (not isinstance(record, list) or len(record) != 2 or
                    not isinstance(record[0], str) or record[0] not in self.contracts
                    or not isinstance(record[1], list) or len(record[1]) != 2):
                raise MechanicsError("invalid admission record")
            name, eq = record
            admitted.append((name, self.contracts[name].checked_equation(*eq)))
        if len(set(admitted)) != len(admitted):
            raise MechanicsError("duplicate admission record")
        return State(state.values, tuple(sorted(admitted)))


def load(path):
    path = Path(path)
    spec = json.loads(path.read_text(encoding="utf-8"))
    theories = {name: (path.parent / desc["theory"]).read_text(encoding="utf-8")
                for name, desc in spec["contracts"].items()}
    return Engine(spec, theories)


if __name__ == "__main__":
    raise SystemExit(play(load))
