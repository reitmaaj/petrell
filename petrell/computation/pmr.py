"""PMR/Datalog integration: immutable relation snapshots and routed responses."""
from collections import Counter
from dataclasses import dataclass
from types import MappingProxyType

from ..pmr import Atom, validate_identifier
from .core import ExecutionStatus, Limits, Request, Value


@dataclass(frozen=True)
class Binding:
    provider: str
    operation: str
    representation: str
    inputs: tuple  # (payload field, predicate, arity)
    outputs: tuple  # (payload field, recv topic)
    limits: Limits = Limits()

    def __post_init__(self):
        if not all(type(x) is str and x for x in
                   (self.provider, self.operation, self.representation)):
            raise ValueError("invalid binding identity")
        if type(self.inputs) is not tuple or type(self.outputs) is not tuple:
            raise ValueError("bindings require immutable tuples")
        if any(type(row) is not tuple or len(row) != 3 for row in self.inputs):
            raise ValueError("input bindings require triples")
        if any(type(row) is not tuple or len(row) != 2 for row in self.outputs):
            raise ValueError("output bindings require pairs")
        fields, topics = set(), set()
        for field, predicate, arity in self.inputs:
            if type(field) is not str or not field or field in fields:
                raise ValueError("invalid or duplicate input field")
            validate_identifier(predicate)
            if predicate in ("send", "recv") or type(arity) is not int or arity < 0:
                raise ValueError("invalid projection predicate or arity")
            fields.add(field)
        fields.clear()
        for field, topic in self.outputs:
            if (type(field) is not str or not field or field in fields or
                    type(topic) is not str or not topic or topic in topics or
                    topic in ("compute", "result")):
                raise ValueError("invalid or duplicate output mapping")
            fields.add(field)
            topics.add(topic)
        if not isinstance(self.limits, Limits):
            raise ValueError("invalid binding limits")

    @classmethod
    def from_mapping(cls, config):
        if set(config) - {"provider", "operation", "representation", "inputs", "outputs", "limits"}:
            raise ValueError("unknown binding key")
        return cls(config["provider"], config["operation"], config["representation"],
                   tuple((field, sig[0], sig[1]) for field, sig in sorted(config["inputs"].items())),
                   tuple(sorted(config["outputs"].items())), Limits(**config.get("limits", {})))

    def project(self, state, derived):
        # Relations are sets; use explicit quantity columns for multiplicities.
        facts = set(a for a, count in state.items() if count > 0) | set(derived)
        result = {}
        for field, predicate, arity in self.inputs:
            rows = [list(a.args) for a in facts if a.signature == (predicate, arity)]
            result[field] = sorted(rows, key=lambda row: Value.of(row).data)
        return Value.of(result)


class ComputationComponent:
    """A network node with explicit per-source bindings and no mutable world access."""
    def __init__(self, registry, bindings):
        checked = {}
        for (source, name), binding in bindings.items():
            if not all(type(x) is str and x for x in (source, name)) or not isinstance(binding, Binding):
                raise ValueError("invalid source or binding")
            if not registry.supports(binding.provider, binding.operation,
                                     binding.representation, binding.limits):
                raise ValueError("unsupported binding: " + name)
            checked[source, name] = binding
        self.registry = registry
        self.bindings = MappingProxyType(checked)

    def capture(self, source, args, state, derived):
        if len(args) != 2 or type(args[0]) not in (str, int) or type(args[1]) is not str:
            raise ValueError("compute message requires request ID and binding name")
        ident, name = args
        binding = self.bindings.get((source, name))
        if binding is None:
            raise ValueError("unauthorized computation binding")
        payload = binding.project(state, derived)
        return Atom("recv", (source, "compute", ident, name, payload.data.decode("utf-8")))

    def advance(self, node, state):
        """Return staged mailbox consumption and routed result atoms."""
        local = state.copy()
        outgoing = {}
        seen = set()
        for atom, count in sorted(state.items(), key=lambda item: Value.of(list(item[0].args)).data):
            if count <= 0:
                continue
            if atom.name != "recv" or len(atom.args) != 5 or atom.args[1] != "compute":
                raise ValueError("unexpected computation mailbox message")
            source, _, ident, name, payload = atom.args
            if count != 1 or (source, ident) in seen:
                raise ValueError("duplicate pending computation request")
            seen.add((source, ident))
            binding = self.bindings[source, name]
            request = Request(Value.of([source, ident, name]).data.decode("utf-8"),
                              binding.operation, binding.representation,
                              Value(payload.encode("utf-8")), binding.limits)
            response = self.registry.compute(binding.provider, request)
            messages = []
            status, outcome = response.status.value, response.outcome or ""
            try:
                data = ({} if response.status in (ExecutionStatus.ERROR, ExecutionStatus.CANCELLED)
                        else response.payload.unpack())
                if not isinstance(data, dict):
                    # An error/unknown result need not contain any rows.
                    if data is not None:
                        raise ValueError("expected result record")
                    data = {}
                for field, topic in binding.outputs:
                    rows = data.get(field, [])
                    if type(rows) is not list:
                        raise ValueError("expected result rows")
                    for row in rows:
                        if type(row) is not list or any(type(v) not in (int, str) for v in row):
                            raise ValueError("output outside PMR term domain")
                        messages.append(Atom("recv", (node, topic, ident, *row)))
            except (TypeError, ValueError):
                messages = []
                status, outcome = ExecutionStatus.ERROR.value, ""
            inbox = outgoing.setdefault(source, Counter())
            inbox.update(messages)
            inbox[Atom("recv", (node, "result", ident, status, outcome))] += 1
            del local[atom]
        return local, outgoing
