import unittest

from petrell.categorical import Game


def spec(safe):
    # Alice may reach a win via risk, but an adversarial outcome loses.
    # A guaranteed command, if included, produces the goal deterministically.
    def eq_phase(phase):
        return ["eq", ["get", "phase"], ["const", "Phase", phase]]

    def outcome(phase):
        return {"effects": [{"field": "phase", "at": [],
                             "value": ["const", "Phase", phase]}]}

    def rule(phase, outcomes):
        return {"params": {"a": "Agent"}, "by": "a",
                "requires": eq_phase(phase), "outcomes": outcomes}

    decisions = {"risk": rule("start", {"win": outcome("win"), "lose": outcome("lose")}),
                 "wait": rule("start", {"wait": outcome("start")})}
    if safe:
        decisions["safe"] = rule("start", {"win": outcome("win")})
    return {"types": {"Agent": ["alice", "bob"], "Phase": ["start", "win", "lose"]},
            "fields": {"phase": {"args": [], "returns": "Phase",
                                  "initial": ["start"], "visibility": "public"}},
            "controller": ["const", "Agent", "alice"],
            "goals": {"victory": eq_phase("win")},
            "terminal": ["not", eq_phase("start")], "decisions": decisions}


class StrategyTests(unittest.TestCase):
    def test_reachable_not_guaranteed(self):
        game = Game.compile(spec(False))
        self.assertTrue(game.explore().proved)
        result = game.winning_region("alice", "victory")
        self.assertEqual(result.status, "proved")
        self.assertFalse(result.initial_winning)
        self.assertEqual(game.decisions(game.initial_state(), "bob"), ())

    def test_rank_decreasing_strategy(self):
        game = Game.compile(spec(True))
        result = game.winning_region("alice", "victory")
        self.assertTrue(result.initial_winning)
        self.assertEqual(dict(result.strategy)[game.initial_state().values],
                         'safe("alice")')
        self.assertEqual(game.winning_region("alice", "victory", max_states=1).status,
                         "unknown")
        self.assertFalse(game.winning_region("bob", "victory").initial_winning)


if __name__ == "__main__":
    unittest.main()
