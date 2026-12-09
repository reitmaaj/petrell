import importlib.util
import itertools
from collections import Counter

import pytest

from petrell.computation import Capability, ExecutionStatus as Status, Limits, Registry, Request, Response, Value
from petrell.computation.linear import Model, OPERATION, REPRESENTATION
from petrell.computation.pmr import Binding, ComputationComponent
from petrell.computation.providers import standard_registry
from petrell.network import Network
from petrell.pmr import Atom, parse


def payload(demand=5):
    return Value.of({
        "variables": [["road", 0, 4, 2], ["river", 0, 5, 3]],
        "constraints": [["supply", 0, 7], ["demand", demand, demand]],
        "coefficients": [[r, c, 1] for r in ("supply", "demand")
                         for c in ("road", "river")],
    })


def request(value=None, limits=Limits()):
    return Request("request", OPERATION, REPRESENTATION, value or payload(), limits)


class Reference:
    """Tiny exhaustive provider, independent of optional solver dependencies."""
    def __init__(self):
        self.calls = []

    def capabilities(self):
        return (Capability(OPERATION, REPRESENTATION),)

    def compute(self, req):
        self.calls.append(req)
        model = Model.from_value(req.payload)
        candidates = []
        for vals in itertools.product(*(range(lo, hi + 1) for _, lo, hi, _ in model.variables)):
            assignment = dict(zip((n for n, *_ in model.variables), vals))
            try:
                cost = model.objective(assignment)
            except ValueError:
                continue
            candidates.append((cost, vals, assignment))
        if not candidates:
            return model.response(req, Status.COMPLETED, "infeasible")
        return model.response(req, Status.COMPLETED, "optimal", min(candidates)[2])


def test_immutable_values_and_strict_limits():
    original = {"b": [1], "a": 2}
    value = Value.of(original)
    original["b"].append(3)
    value.unpack()["b"].append(4)
    assert value.data == b'{"a":2,"b":[1]}'
    for invalid in (float("nan"), {1: "not a string key"}, object()):
        with pytest.raises(ValueError):
            Value.of(invalid)
    with pytest.raises(ValueError):
        Value(b'{"b":1,"a":2}')
    with pytest.raises(ValueError):
        Limits(timeout_ms=True)
    with pytest.raises(ValueError):
        Limits(output_bytes=0)


def test_registry_and_limits():
    r, provider = Registry(), Reference()
    r.register("ref", provider)
    with pytest.raises(ValueError):
        r.register("ref", provider)
    assert r.compute("missing", request()).status is Status.ERROR
    assert r.compute("ref", request(limits=Limits(timeout_ms=1))).status is Status.ERROR
    assert not provider.calls
    assert r.compute("ref", request()).outcome == "optimal"
    assert r.compute("ref", request(limits=Limits(output_bytes=1))).status is Status.ERROR


@pytest.mark.parametrize("kind", ["raise", "wrong_id", "wrong_type"])
def test_bad_providers(kind):
    class Bad(Reference):
        def compute(self, req):
            if kind == "raise":
                raise RuntimeError("private diagnostic")
            if kind == "wrong_id":
                return Response("wrong", Status.COMPLETED, "optimal")
            return {}
    registry = Registry()
    registry.register("bad", Bad())
    response = registry.compute("bad", request())
    assert response.status is Status.ERROR
    assert response.request_id == "request"
    assert b"private diagnostic" not in response.evidence.data


@pytest.mark.parametrize("mutation", [
    lambda p: p["variables"].append(p["variables"][0]),
    lambda p: p["variables"].append(["bad", True, 3, 1]),
    lambda p: p["constraints"].append(["bad", 10, 0]),
    lambda p: p["coefficients"].append(["absent", "road", 1]),
    lambda p: p["coefficients"].append(p["coefficients"][0]),
])
def test_bad_models(mutation):
    data = payload().unpack()
    mutation(data)
    with pytest.raises(ValueError):
        Model.from_value(Value.of(data))


@pytest.mark.parametrize("assignment", [
    {"road": 5, "river": 0}, {"road": 4, "river": 0},
    {"road": 4}, {"road": True, "river": 4},
])
def test_exact_validation(assignment):
    with pytest.raises(ValueError):
        Model.from_value(payload()).objective(assignment)


def world():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    return parse((root / "examples/computation/world.pmr").read_text())


def setup_network(doc=None, provider=None, channels=None):
    provider = provider or Reference()
    registry = Registry()
    registry.register("ref", provider)
    binding = Binding("ref", OPERATION, REPRESENTATION,
                      (("variables", "variable", 4), ("constraints", "constraint", 3),
                       ("coefficients", "coefficient", 3)),
                      (("assignments", "allocation"), ("objective", "cost")))
    node = ComputationComponent(registry, {("world", "transport"): binding})
    net = Network({"world": doc or world(), "solver": node},
                  channels=channels if channels is not None else {
                      ("world", "solver"), ("solver", "world")})
    return net, provider


def test_three_barriers_and_generated_values():
    net, provider = setup_network()
    net.superstep()
    assert len(provider.calls) == 0
    assert net.state("world")[Atom("pending", ("market_1",))] == 1
    assert len(net.state("solver")) == 1
    net.superstep()
    assert len(provider.calls) == 1
    assert not net.state("solver")
    assert net.state("world")[Atom("recv", ("solver", "allocation", "market_1", "river", 1))] == 1
    net.superstep()
    assert net.state("world")[Atom("transport_cost", (11,))] == 1
    assert net.state("world")[Atom("shipped", ("road", 4))] == 1
    assert net.state("world")[Atom("shipped", ("river", 1))] == 1
    assert not any(a.name == "recv" for a in net.state("world"))
    net.superstep()
    assert len(provider.calls) == 1


def test_abort_and_replayable_request():
    net, provider = setup_network()
    phase = net.begin()
    phase.advance("world")
    phase.abort()
    assert not net.state("solver")
    assert net.epoch == 0
    net.superstep()
    mailbox = net.state("solver")
    phase = net.begin()
    phase.advance("solver")
    phase.abort()
    assert net.state("solver") == mailbox
    assert not any(a.name == "recv" for a in net.state("world"))
    net.superstep()
    assert len(provider.calls) == 2
    assert provider.calls[0] == provider.calls[1]
    net.superstep()
    assert net.state("world")[Atom("transport_cost", (11,))] == 1


def test_projection_pre_wave_snapshot_and_privacy():
    doc = parse('open("x"). private("secret"). source("v",0,3,1). '
                'variable(V,L,H,C) :- source(V,L,H,C). '
                'open(T), source(V,L,H,C) -> send("solver","compute",T,"transport"), source(V,L,9,C).')
    net, provider = setup_network(doc)
    net.superstep()
    net.superstep()
    data = provider.calls[0].payload.unpack()
    assert data == {"variables": [["v", 0, 3, 1]], "constraints": [], "coefficients": []}
    assert b"secret" not in provider.calls[0].payload.data


def test_unauthorized_binding_aborts():
    net, _ = setup_network(parse('open(). open() -> send("solver","compute",1,"missing").'))
    with pytest.raises(ValueError, match="unauthorized"):
        net.superstep()
    assert net.epoch == 0
    assert net.state("world") == Counter({Atom("open"): 1})


def test_reverse_channel_required():
    with pytest.raises(ValueError, match="bidirectional"):
        setup_network(channels={("world", "solver")})


def test_malformed_provider_rows_do_not_partially_publish():
    class Bad(Reference):
        def compute(self, req):
            return Response(req.id, Status.COMPLETED, "optimal",
                            Value.of({"assignments": [["road", 1], ["river", 1.5]]}))
    net, _ = setup_network(provider=Bad())
    net.superstep()
    net.superstep()
    assert net.state("world")[Atom("recv", ("solver", "result", "market_1", "error", ""))] == 1
    assert not any(a.name == "recv" and a.args[1] == "allocation" for a in net.state("world"))


@pytest.mark.parametrize("provider,module", [("highs", "scipy"), ("cp_sat", "ortools"), ("z3", "z3")])
def test_real_solvers(provider, module):
    if importlib.util.find_spec(module) is None:
        pytest.skip("optional solver not installed")
    registry = standard_registry()
    for demand in range(10):
        req = request(payload(demand))
        expected = Reference().compute(req)
        actual = registry.compute(provider, req)
        assert actual.status is Status.COMPLETED, actual
        assert actual.outcome == expected.outcome
        if actual.outcome == "optimal":
            assert actual.payload.unpack()["objective"] == expected.payload.unpack()["objective"]
            assert Model.from_value(req.payload).objective(dict(actual.payload.unpack()["assignments"])) == expected.payload.unpack()["objective"][0][0]
    from examples.computation.__main__ import build
    net = build(provider)
    for _ in range(3):
        net.superstep()
    assert net.state("world")[Atom("transport_cost", (11,))] == 1


def test_failure_never_exports_assignment_rows():
    class Bad(Reference):
        def compute(self, req):
            return Response(req.id, Status.ERROR, "feasible",
                            Value.of({"assignments": [["road", 2]]}))
    net, _ = setup_network(provider=Bad())
    net.superstep()
    net.superstep()
    assert not any(a.name == "recv" and a.args[1] == "allocation" for a in net.state("world"))


def test_smtlib():
    pytest.importorskip("z3")
    registry = standard_registry()
    for assertion, expected in (("(= x 42)", "sat"), ("(and (= x 42) (= x 0))", "unsat")):
        req = Request("smt", "constraint.satisfy/v1", "smtlib2/v1", Value.of({
            "script": [["(declare-const x Int) (assert " + assertion + ")"]]}))
        result = registry.compute("z3", req)
        assert result.outcome == expected
        if expected == "sat":
            assert result.payload.unpack()["assignments"] == [["x", 42]]
