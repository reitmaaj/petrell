"""Verify the frozen treasure graph against the original PMR game."""
from collections import Counter
from itertools import product
from pathlib import Path
import unittest

from graphs import fixture
from petrell import Atom, Game, parse


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
CHOICES = {"waiting": "take", "passed": "decline", "owns": "ack_win", "missed": "ack_loss"}


def choice(transition):
    local, = (atom for atom in transition.rhs if atom.name != "send")
    return CHOICES[local.name]


def submit(game, edge):
    def select(player, state, options):
        move = edge["choices"][player]
        if move != "defer":
            return next(t for t in options if choice(t) == move)

    def resolve(options):
        if len(options) == 1:
            return options[0]
        award = Atom("owns", (edge["tie"], "cave"))
        return next(t for t in options if award in t.rhs)

    game.round(select, select_world=resolve)


class TreasureBaseline(unittest.TestCase):
    def check_position(self, game, row):
        self.assertFalse(game.options("world"))
        owner = row["owner"]
        world = [Atom("at", (p, "cave")) for p in game.players]
        world.append(Atom("empty" if owner else "treasure", ("cave",)))
        if owner:
            world.append(Atom("owns", (owner, "cave")))
        self.assertEqual(game.state("world"), Counter(world))
        for p in game.players:
            view = row["players"][p]
            name = view["state"]
            facts = [Atom(name, ("cave",) if name in ("owns", "missed") else ())]
            if view["message"]:
                facts.append(Atom("recv", ("world", view["message"], "cave")))
            self.assertEqual(game.state(p), Counter(facts))
            menu = [choice(t) for t in game.options(p)]
            self.assertEqual(menu + (["defer"] if menu else []), view["choices"])

    def test_round_graph(self):
        world, brain = (parse((EXAMPLES / f"{n}.pmr").read_text(encoding="utf-8"))
                        for n in ("world", "brain"))
        graph = fixture("treasure")
        rows = {r["id"]: r for r in graph["states"]}
        paths = {graph["initial"]: []}
        pending = [graph["initial"]]
        for key in pending:
            row = rows[key]
            menus = [row["players"][p]["choices"] for p in ("alice", "bob")]
            expected = []
            for a, b in product(*(m or [None] for m in menus)):
                if a or b:
                    ties = ("alice", "bob") if a == b == "take" else (None,)
                    expected.extend((a, b, tie) for tie in ties)
            actual = [(e["choices"]["alice"], e["choices"]["bob"], e["tie"])
                      for e in row["edges"]]
            self.assertCountEqual(expected, actual, key)
            for edge in row["edges"]:
                with self.subTest(state=key, edge=edge):
                    game = Game(world, {"alice": brain, "bob": brain})
                    game.world_phase(100)
                    for previous in paths[key]:
                        submit(game, previous)
                    self.check_position(game, row)
                    submit(game, edge)
                    target = edge["to"]
                    self.check_position(game, rows[target])
                    if target not in paths:
                        paths[target] = paths[key] + [edge]
                        pending.append(target)
        self.assertEqual(paths.keys(), rows.keys())
        self.assertEqual(len(paths), 20)
        self.assertEqual(sum(len(r["edges"]) for r in rows.values()), 54)
