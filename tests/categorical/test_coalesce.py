import unittest
from random import Random

from petrell.categorical import Game
from petrell.categorical.__main__ import play


class CoalesceTests(unittest.TestCase):
    def test_accumulated_public_events(self):
        raw = {
            "types": {"Agent": ["commander", "unit"]},
            "fields": {
                "turn": {"args": [], "returns": "Agent", "initial": ["commander"],
                         "visibility": "public"},
                "next": {"args": ["Agent"], "returns": "Agent",
                         "initial": ["unit", "commander"],
                         "visibility": "public", "mutable": False}
            },
            "controller": ["get", "turn"],
            "decisions": {"act": {
                "params": {"a": "Agent"}, "by": "a",
                "outcomes": {"acted": {"reveal": "public", "effects": [
                    {"field": "turn", "at": [],
                     "value": ["get", "next", ["var", "a"]]}]}}
            }}
        }
        game = Game.compile(raw)
        frames = []

        class Session:
            def display(self, frame, write):
                frames.append(frame)

        answers = iter(("1", "q"))
        state = play(game, humans={"commander"}, rounds=5, rng=Random(0),
                     session=Session(), read=lambda _: next(answers),
                     write=lambda _: None, coalesce=True)
        self.assertEqual(state.revision, 2)
        self.assertEqual([f.epoch for f in frames], [0, 2])
        self.assertEqual(frames[1].derived, (
            'event("e1","act","commander")',
            'argument("e1","a","commander")',
            'outcome("e1","acted")',
            'event("e2","act","unit")',
            'argument("e2","a","unit")',
            'outcome("e2","acted")',
        ))
        self.assertTrue(frames[1].options)
