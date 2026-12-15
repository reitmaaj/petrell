import unittest

from petrell.mechanics import MechanicsError, Inconclusive, Session, digest
from petrell.proteus_profiles import Profile, Prepared, Registry


def profile(name):
    """Independent finite transition table runtime, not a universal formalism."""
    def prepare(artifact, evidence):
        def execute(request, limit):
            if limit < 2:
                raise Inconclusive("native budget")
            op, *args = request
            if op == "init": return "start"
            if op == "turn": return "actor" if args[0] == "start" else ()
            if op == "observe": return args[0]
            if op == "decisions": return ("go",)
            if op == "advance": return ("call", "solver", args[0], "resume-token")
            if op == "resume": return ("ok", args[1])
            return ("reject",)
        return Prepared(digest(artifact), digest(evidence), execute)
    def verify(artifact, evidence, prepared):
        return (artifact == {"rule": "go"} and evidence == "approved"
                and prepared.artifact_identity == digest(artifact)
                and prepared.evidence_identity == digest(evidence))
    return Profile(name, "v1", prepare, verify)


class ProfileTests(unittest.TestCase):
    def test_new_runtime_name_and_capabilities(self):
        registry = Registry()
        registry.register(profile("independent-test-language"))
        engine = registry.admit("independent-test-language", {"rule": "go"}, "approved",
            capabilities={"solver": ("v1", lambda x: "finished")})
        s = Session.start(engine)
        s.act("actor", "go")
        self.assertEqual(engine.observe(s.state, "actor"), "finished")
        self.assertIsNone(engine.turn(s.state))
        self.assertEqual(engine.restore(engine.snapshot(s.state)), s.state)
        with self.assertRaises(MechanicsError):
            registry.admit("independent-test-language", {"rule": "go"}, "forged")
        with self.assertRaises(MechanicsError):
            registry.register(profile("independent-test-language"))

    def test_failed_capability_does_not_commit(self):
        registry = Registry()
        registry.register(profile("test"))
        e = registry.admit("test", {"rule": "go"}, "approved",
                           capabilities={"solver": ("v1", lambda _: None)})
        s = Session.start(e)
        with self.assertRaises(Inconclusive):
            s.act("actor", "go")
        self.assertEqual(s.state, "start")


if __name__ == "__main__":
    unittest.main()
