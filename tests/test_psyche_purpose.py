import unittest
from collections import Counter

from petrell import Atom
from examples.psyche.scenario import load_game, round_once, scripted, seeded_world
from examples.psyche.policy import autonomous, compulsory, decision_key, decision_tiers


def waits(game):
    return {p: [("wait", p)] for p in game.players}


class PurposeTests(unittest.TestCase):
    def test_purpose_persists_until_confirmed_state(self):
        game = load_game()
        scripts = waits(game)
        scripts["aino"] = [("resolve_secure", "hero"), ("protect", "hero")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("focus", ("secure", "hero")), game.state("aino"))
        self.assertIn(Atom("goal", ("secure", "hero", "active")), game.state("aino"))
        scripts = waits(game)
        scripts["aino"] = [("prepare", "aino")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("goal", ("secure", "hero", "active")), game.state("aino"))
        scripts = waits(game)
        scripts["aino"] = [("protect", "hero")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("goal", ("secure", "hero", "active")), game.state("aino"))
        round_once(game, scripted(game, waits(game)))
        self.assertIn(Atom("goal", ("secure", "hero", "fulfilled")), game.state("aino"))

    def test_active_purpose_excludes_new_adoption_but_not_human_deeds(self):
        game = load_game()
        scripts = waits(game)
        scripts["hero"] = [("scheme", "mael"), ("wait", "hero")]
        round_once(game, scripted(game, scripts))
        fallback = scripted(game, waits(game))
        found = []
        def select(name, state, options):
            forced = compulsory(options)
            if forced is not None:
                return forced
            if name == "hero":
                keys = {decision_key(t) for t in options}
                self.assertIn(("abandon_crown", "mael"), keys)
                self.assertIn(("share", "aino"), keys)
                self.assertNotIn(("resolve_help", "aino"), keys)
                found.append(True)
            return fallback(name, state, options)
        round_once(game, select)
        self.assertTrue(found)
        self.assertIn(Atom("goal", ("crown", "mael", "active")), game.state("hero"))

    def test_obsolete_crown_purpose_has_explicit_abandonment_step(self):
        game = load_game()
        scripts = waits(game)
        scripts["hero"] = [("scheme", "mael"), ("wait", "hero")]
        scripts["aino"] = [("arm", "aino")]
        round_once(game, scripted(game, scripts))
        scripts = waits(game)
        scripts["aino"] = [("prepare", "aino")]
        round_once(game, scripted(game, scripts))
        scripts = waits(game)
        scripts["aino"] = [("claim", "mael")]
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("crown", ("aino",)), game.state("world"))
        fallback = scripted(game, waits(game))
        found = []
        def select(name, state, options):
            forced = compulsory(options)
            if forced is not None:
                return forced
            if name == "hero" and not found:
                view = game.network.derived_at(name, state)
                ranks = decision_tiers(view)
                self.assertEqual(ranks["abandon_crown", "mael"], 120)
                found.append(True)
                return next(t for t in options if decision_key(t) == ("abandon_crown", "mael"))
            return fallback(name, state, options)
        round_once(game, select)
        self.assertTrue(found)
        self.assertIn(Atom("goal", ("crown", "mael", "abandoned")), game.state("hero"))

    def test_autonomous_choices_follow_highest_admissible_tier(self):
        game = load_game()
        npc = autonomous(game, 7)
        seen = Counter()
        def select(name, state, options):
            chosen = npc(name, state, options)
            if compulsory(options) is None:
                view = game.network.derived_at(name, state)
                ranks = decision_tiers(view)
                best = max(ranks[decision_key(t)] for t in options)
                self.assertEqual(ranks[decision_key(chosen)], best)
                for a in view:
                    if a.name == "engaged":
                        seen[name, *a.args] += 1
            return chosen
        world = seeded_world(7)
        for _ in range(30):
            round_once(game, select, world)
            for p in game.players:
                state = game.state(p)
                self.assertEqual(sum(n for a,n in state.items() if a.name == "focus"), 1)
                self.assertLessEqual(sum(n for a,n in state.items()
                                         if a.name == "goal" and a.args[-1] == "active"), 1)
        self.assertGreaterEqual(max(seen.values()), 4)
        self.assertGreaterEqual(len(seen), 3)


if __name__ == "__main__":
    unittest.main()
