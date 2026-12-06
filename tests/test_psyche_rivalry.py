import unittest
from collections import Counter

from petrell import Atom
from examples.psyche.scenario import load_game, round_once, scripted, public_actions
from examples.psyche.policy import autonomous, compulsory, decision_key
from examples.psyche.__main__ import decision_record


def waits(game):
    return {p: [("wait", p)] for p in game.players}


class RivalryTests(unittest.TestCase):
    def test_scheme_prepare_claim_changes_world_and_fulfills_goal(self):
        game = load_game()
        scripts = waits(game)
        scripts["hero"] = [("scheme", "mael"), ("prepare", "hero")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("goal", ("crown", "mael", "active")), game.state("hero"))
        scripts = waits(game)
        scripts["hero"] = [("arm", "hero")]
        round_once(game, scripted(game, scripts))
        scripts = waits(game)
        scripts["hero"] = [("claim", "mael")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("crown", ("hero",)), game.state("world"))
        self.assertIn(("hero", "claim", "mael", "victory"), public_actions(game))
        round_once(game, scripted(game, waits(game)))
        self.assertIn(Atom("goal", ("crown", "mael", "fulfilled")), game.state("hero"))

    def test_loss_produces_grief_and_wrath(self):
        game = load_game()
        scripts = waits(game)
        scripts["mael"] = [("raid", "aino")]
        round_once(game, scripted(game, scripts))
        self.assertIn(("mael", "raid", "aino", "burned"), public_actions(game))
        self.assertTrue(any(a.name == "estate" and a.args[0] == "aino"
                            and a.args[-1] == "lost" for a in game.state("world")))
        round_once(game, scripted(game, waits(game)))
        self.assertIn(Atom("emotion", ("grief", "mael", 3)), game.state("aino"))
        self.assertIn(Atom("emotion", ("wrath", "mael", 3)), game.state("aino"))
        scripts = waits(game)
        scripts["aino"] = [("mourn", "mael"), ("wait", "aino")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("emotion", ("grief", "mael", 2)), game.state("aino"))

    def test_defeat_regret_and_doubt(self):
        game = load_game()
        scripts = waits(game)
        scripts["aino"] = [("claim", "mael")]
        round_once(game, scripted(game, scripts))
        self.assertIn(("aino", "claim", "mael", "defeat"), public_actions(game))
        self.assertIn(Atom("crown", ("mael",)), game.state("world"))
        round_once(game, scripted(game, waits(game)))
        self.assertIn(Atom("emotion", ("regret", "mael", 2)), game.state("aino"))
        self.assertIn(Atom("emotion", ("doubt", "mael", 2)), game.state("aino"))

    def test_brooding_and_rationalizing_change_private_affect(self):
        game = load_game()
        scripts = waits(game)
        scripts["mael"] = [("raid", "aino")]
        round_once(game, scripted(game, scripts))
        scripts = waits(game)
        scripts["mael"] = [("rationalize", "aino"), ("wait", "mael")]
        scripts["aino"] = [("brood", "mael"), ("wait", "aino")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("emotion", ("guilt", "aino", 0)), game.state("mael"))
        self.assertIn(Atom("emotion", ("hubris", "aino", 4)), game.state("mael"))
        self.assertIn(Atom("emotion", ("wrath", "mael", 5)), game.state("aino"))

    def test_seeded_simulation_exhibits_material_action_and_variety(self):
        game = load_game()
        choose = autonomous(game, 7)
        deeds = Counter()
        for _ in range(30):
            round_once(game, choose)
            deeds.update(a for _, a, _, _ in public_actions(game))
            self.assertEqual(sum(n for a,n in game.state("world").items()
                                 if a.name == "crown"), 1)
        material = {"prepare", "arm", "venture", "duel", "raid", "claim", "protect"}
        self.assertGreaterEqual(sum(deeds[a] for a in material), 15)
        self.assertGreaterEqual(len(material & deeds.keys()), 4)
        self.assertLess(deeds["comfort"] + deeds["praise"], 30)

    def test_decision_trace_uses_exact_local_reasons(self):
        game = load_game()
        fallback = scripted(game, waits(game))
        captured = []
        def select(name, state, options):
            chosen = fallback(name, state, options)
            if name == "hero" and decision_key(chosen):
                captured.extend(decision_record(game, name, state, chosen, 1))
            return chosen
        round_once(game, select)
        self.assertIn(Atom("decision", ("hero", 1, "wait", "hero")), captured)
        self.assertTrue(all(a.args[0] == "hero" for a in captured))


if __name__ == "__main__":
    unittest.main()
