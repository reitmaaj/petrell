import unittest
from dataclasses import dataclass

from petrell.mechanics import Session, MechanicsError, Inconclusive
from petrell.computation import Capability, Registry, Response, Value, ExecutionStatus
from petrell.computation.proteus import bind


class Provider:
    def __init__(self, status=ExecutionStatus.COMPLETED):
        self.status = status
        self.requests = []

    def capabilities(self):
        return (Capability("solve/v1", "json/v1", frozenset({"timeout_ms"})),)

    def compute(self, request):
        self.requests.append(request)
        return Response(request.id, self.status,
                        "sat" if self.status == ExecutionStatus.COMPLETED else None,
                        Value.of({"answer": 42}))


class TransportTests(unittest.TestCase):
    def test_explicit_computation_binding(self):
        registry = Registry()
        provider = Provider()
        registry.register("reference", provider)
        version, fn = bind(registry, provider="reference", operation="solve/v1",
                           representation="json/v1", version="1", limits={"timeout_ms": 10})
        result = fn('{"input":2}')
        self.assertEqual(result, ["completed", "sat", '{"answer":42}', "null"])
        self.assertEqual(provider.requests[0].limits.timeout_ms, 10)
        self.assertEqual(provider.requests[0].payload.unpack(), {"input": 2})
        self.assertEqual(fn('{ "input": 2 }'), result)
        self.assertEqual(provider.requests[0].id, provider.requests[1].id)
        with self.assertRaises(MechanicsError):
            bind(registry, provider="reference", operation="solve/v1",
                 representation="json/v1", version="1", limits={"memory_bytes": 4})

    def test_timeout_remains_explicit(self):
        registry = Registry()
        registry.register("reference", Provider(ExecutionStatus.TIMEOUT))
        _, fn = bind(registry, provider="reference", operation="solve/v1",
                     representation="json/v1", version="1")
        self.assertEqual(fn("{}")[:2], ["timeout", ""])

    def test_host_does_not_commit_failure(self):
        class Engine:
            def initialize(self): return ("a", 0)
            def turn(self, state): return state[0]
            def decisions(self, state, actor): return ("move",)
            def advance(self, state, actor, decision):
                raise Inconclusive("budget")
        session = Session.start(Engine())
        with self.assertRaises(MechanicsError):
            session.act("b", "move")
        with self.assertRaises(Inconclusive):
            session.act("a", "move")
        self.assertEqual(session.state, ("a", 0))


if __name__ == "__main__":
    unittest.main()
