import unittest
from collections import Counter

from petrell import Atom
from examples.psyche.profiles import ACTORS, EMOTIONS, MEMORIES, GOALS, brain
from examples.psyche.policy import autonomous, compulsory, decision_key, reasons
from examples.psyche.scenario import load_game, round_once, scripted, verify_boundary


def value(state, name, *prefix):
    rows = [a.args[-1] for a in state.elements()
            if a.name == name and a.args[:-1] == prefix]
    if len(rows) != 1:
        raise AssertionError((name, prefix, rows))
    return rows[0]


def wait_scripts():
    return {p: [("wait", p)] for p in ACTORS}


class PsycheTests(unittest.TestCase):
    def test_initial_boundary_and_independent_profiles(self):
        game = load_game()
        verify_boundary(game)
        self.assertNotEqual(value(game.state("hero"), "value", "mercy"),
                            value(game.state("mael"), "value", "mercy"))
        for p in ACTORS:
            self.assertEqual(value(game.state(p), "identity"), p)
            self.assertTrue(brain(p).rules)

    def test_insult_appraisal_and_witness_belief(self):
        game = load_game()
        scripts = wait_scripts()
        scripts["mael"] = [("insult", "hero")]
        round_once(game, scripted(game, scripts))
        # Reports arrive only at the barrier; appraise on the following turn.
        round_once(game, scripted(game, wait_scripts()))
        hero, aino = game.state("hero"), game.state("aino")
        self.assertGreaterEqual(value(hero, "emotion", "anger", "mael"), 3)
        self.assertGreaterEqual(value(hero, "memory", "injury", "mael"), 3)
        self.assertEqual(value(aino, "credence", "trustworthy", "mael"), 2)
        self.assertNotEqual(value(hero, "credence", "trustworthy", "mael"),
                            value(aino, "credence", "trustworthy", "mael"))

    def test_forgiveness_changes_emotion_not_memory_or_trust(self):
        game = load_game()
        scripts = wait_scripts()
        scripts["mael"] = [("insult", "hero")]
        round_once(game, scripted(game, scripts))
        scripts = wait_scripts()
        scripts["hero"] = [("forgive", "mael"), ("wait", "hero")]
        round_once(game, scripted(game, scripts))
        s = game.state("hero")
        self.assertEqual(value(s, "emotion", "anger", "mael"), 1)
        self.assertEqual(value(s, "memory", "injury", "mael"), 4)
        self.assertEqual(value(s, "bond", "mael", "trust"), 0)

    def test_commitment_fulfilled_only_after_confirmed_deed(self):
        game = load_game()
        scripts = wait_scripts()
        scripts["hero"] = [("resolve_help", "aino"), ("share", "aino")]
        round_once(game, scripted(game, scripts))
        self.assertEqual(value(game.state("hero"), "goal", "help", "aino"), "active")
        self.assertEqual(value(game.state("hero"), "commitment", "help", "aino"), 3)
        round_once(game, scripted(game, wait_scripts()))
        self.assertEqual(value(game.state("hero"), "goal", "help", "aino"), "fulfilled")
        self.assertEqual(value(game.state("hero"), "commitment", "help", "aino"), 0)

    def test_conflicting_reasons_and_human_override(self):
        game = load_game()
        seen = []
        fallback = scripted(game, wait_scripts())
        def select(name, state, options):
            forced = compulsory(options)
            if forced is not None:
                return forced
            if name == "hero":
                why = reasons(game.network.derived_at(name, state))
                bucket = why["share", "aino"]
                seen.append(bucket)
                return next(t for t in options if decision_key(t) == ("share", "aino"))
            return fallback(name, state, options)
        round_once(game, select)
        self.assertIn(("support", "mercy"), seen[0])
        self.assertIn(("oppose", "hunger"), seen[0])

    def test_thought_budget_and_single_action(self):
        game = load_game()
        scripts = wait_scripts()
        scripts["hero"] = [("resolve_help", "aino"), ("abandon_help", "aino")]
        seen = []
        fallback = scripted(game, scripts)
        def select(name, state, options):
            if name == "hero" and Atom("thought", (0,)) in state:
                seen.append(1)
                self.assertTrue(all(any(a.name == "send" for a in t.rhs)
                                    for t in options))
                return next(t for t in options if decision_key(t) == ("wait", "hero"))
            return fallback(name, state, options)
        round_once(game, select)
        self.assertEqual(seen, [1])
        self.assertEqual(value(game.state("hero"), "goal", "help", "aino"), "abandoned")

    def test_competing_gifts_and_failed_commitment(self):
        game = load_game()
        # Aino starts with three food; both gifts fill her five slots.
        scripts = {"hero":[("share","aino")], "mael":[("share","aino")],
                   "aino":[("wait","aino")]}
        round_once(game, scripted(game, scripts))
        self.assertEqual(next(a.args[1] for a in game.state("world")
                              if a.name == "body" and a.args[0] == "aino"), 5)
        scripts = {"hero":[("resolve_help","aino"), ("share","aino")],
                   "mael":[("wait","mael")], "aino":[("wait","aino")]}
        round_once(game, scripted(game, scripts))
        self.assertIn(Atom("last", ("hero","share","aino","full")), game.state("world"))
        round_once(game, scripted(game, wait_scripts()))
        self.assertEqual(value(game.state("hero"),"goal","help","aino"),"active")

    def test_questioning_belief_does_not_change_affective_trust(self):
        game = load_game()
        scripts = wait_scripts()
        scripts["hero"] = [("question", "mael"), ("wait", "hero")]
        round_once(game, scripted(game, scripts))
        s = game.state("hero")
        self.assertEqual(value(s, "credence", "trustworthy", "mael"), 2)
        self.assertEqual(value(s, "bond", "mael", "trust"), 1)
        self.assertEqual(value(s, "memory", "injury", "mael"), 2)

    def test_repeated_deeds_change_values_only_after_confirmation(self):
        game = load_game()
        for i in range(3):
            scripts = wait_scripts()
            scripts["mael"] = [("insult", "hero")]
            round_once(game, scripted(game, scripts))
            self.assertEqual(value(game.state("mael"), "value", "mercy"), 1)
        round_once(game, scripted(game, wait_scripts()))
        self.assertEqual(value(game.state("mael"), "value", "mercy"), 0)
        self.assertEqual(value(game.state("mael"), "habit", "mercy"), 0)

    def test_autonomous_replay_and_bounds(self):
        def run():
            game = load_game()
            choose = autonomous(game, 19)
            for _ in range(12):
                round_once(game, choose)
                for p in ACTORS:
                    s = game.state(p)
                    for pred in ("need","emotion","bond","memory","credence","value","commitment"):
                        self.assertTrue(all(0 <= a.args[-1] <= 5 for a in s if a.name == pred))
                    for pred,n in (("emotion",len(EMOTIONS)*3),
                                   ("memory",len(MEMORIES)*3),("goal",len(GOALS)*3),
                                   ("last_event",3),("commitment",len(GOALS)*3)):
                        self.assertEqual(sum(c for a,c in s.items() if a.name == pred),n)
                    self.assertTrue(all(c == 1 for a,c in s.items() if a.name in
                                        ("emotion","memory","goal","commitment","last_event")))
            return [game.state(p) for p in ("world",*ACTORS)]
        self.assertEqual(run(),run())


if __name__ == "__main__":
    unittest.main()
