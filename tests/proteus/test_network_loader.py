"""Network packages bind a shared controller to opaque values after one translation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from petrell import loader
from petrell.mechanics import MechanicsError


COMPONENTS = [["p", ["same", []]], ["q", ["same", []]]]
ROUTE = ["p", "q", "hello"]
ENVELOPE = ["network-v1", COMPONENTS, [ROUTE], ["q"]]


class NetworkLoaderTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        folder = self.root / "sample"
        folder.mkdir()
        self.definition = folder / "formalism.json"
        self.spec = dict(grammars=["Echo.mg"], root="Input", encoding="plain",
                         translator="translate", controller="controller",
                         tree="leaf-text-v1", output="network-v1")
        self.definition.write_text(json.dumps(self.spec))
        (folder / "Echo.mg").write_text(
            'module Echo; export Input; Input := "(" Word ")"; Word := [^()]+;')
        self.translator = folder / "translate"
        self.reply(["ok", ENVELOPE])
        (folder / "controller").write_text(
            'artifact game : T { entry(q) := if fst(snd(q)) = "init" then fst(q) else [] }')
        self.manifest = self.root / "game.json"
        self.manifest.write_text(json.dumps(dict(formalism="sample", scenario="input")))
        self.source = self.root / "input"
        self.source.write_bytes(b"(test)")

    def reply(self, value):
        self.translator.write_text('artifact translate : T { entry(q) := ' + json.dumps(value) + ' }')

    def load(self, **kw):
        return loader.load_network(self.manifest, formalism_root=self.root, **kw)

    def test_one_translation_and_distinct_origins_for_identical_configurations(self):
        service = loader.reader_service()
        with patch.object(service, "read", wraps=service.read) as check, \
                patch.object(loader.relations, "execute", wraps=loader.relations.execute) as run, \
                patch.object(loader, "prepare_controller", wraps=loader.prepare_controller) as bind:
            net = self.load()
            check.assert_called_once()
            run.assert_called_once()
            self.assertEqual(bind.call_count, 2)
            self.assertEqual([c.kwargs["origin"][-2:] for c in bind.call_args_list],
                             [["network-v1", "p"], ["network-v1", "q"]])
        self.assertEqual(net.automatic, {"q"})
        self.assertEqual(net.channels, {tuple(ROUTE)})
        self.assertNotEqual(net.ports["p"].identity, net.ports["q"].identity)
        saved = net.snapshot(net.initialize())
        for name, config in COMPONENTS:
            self.assertEqual(saved["components"][name]["state"], config)
        self.assertEqual(self.load().restore(saved), net.initialize())
        self.source.write_bytes(b"(changed)")
        with self.assertRaisesRegex(MechanicsError, "snapshot"):
            self.load().restore(saved)

    def test_route_and_limits_reach_every_engine(self):
        net = self.load(route="TM", limit=50000, max_calls=0, max_messages=1)
        self.assertEqual(net.max_messages, 1)
        for port in net.ports.values():
            engine = port.engine
            self.assertEqual((engine.language, engine.limit, engine.max_calls), ("M", 50000, 0))

    def test_loader_choice_depends_only_on_descriptor(self):
        with self.assertRaisesRegex(MechanicsError, "single-engine"):
            loader.load(self.manifest, formalism_root=self.root)
        for wrong in (None, "network", True):
            self.definition.write_text(json.dumps(dict(self.spec, output=wrong)))
            with self.assertRaisesRegex(MechanicsError, "formalism output"):
                self.load()
        del self.spec["output"]
        self.definition.write_text(json.dumps(self.spec))
        with self.assertRaisesRegex(MechanicsError, "network-v1"):
            self.load()
        # A single-engine translator may return exactly the same data.
        engine = loader.load(self.manifest, formalism_root=self.root)
        self.assertEqual(engine.snapshot(engine.initialize())["state"], ENVELOPE)

    def test_reject_wiring_before_specialization(self):
        invalid = [[], "network-v1", ENVELOPE[:3], ENVELOPE + [[]],
                   ["network-v2", *ENVELOPE[1:]]]
        for field, variants in (
            (1, ["pq", [], ["pq"], [["p"]], [["", []]], [[[], []]], COMPONENTS * 2]),
            (2, ["abc", ["abc"], [ROUTE[:2]], [ROUTE, ROUTE], [["p", "q", ""]],
                 [["p", [], "hello"]], [["z", "q", "hello"]], [["p", "z", "hello"]]]),
            (3, ["q", ["z"], [[]], ["q", "q"]]),
        ):
            for value in variants:
                envelope = ENVELOPE.copy()
                envelope[field] = value
                invalid.append(envelope)
        with patch.object(loader, "prepare_controller") as bind:
            for value in invalid:
                with self.subTest(value=value), patch.object(loader.Language, "translate", return_value=value):
                    with self.assertRaises(MechanicsError):
                        self.load()
            bind.assert_not_called()

    def test_translation_rejections(self):
        for diagnostic, pattern in [
            ("bad name", "translator rejected: bad name"),
            (["ambiguous", "peer", [[], []], ["open", "play"]], "role peer clause 2.*ambiguous.*play"),
            (["bad", [], "no index", []], "invalid translator reply"),
        ]:
            self.reply(["reject", diagnostic])
            with self.subTest(diagnostic=diagnostic), self.assertRaisesRegex(MechanicsError, pattern):
                self.load()
