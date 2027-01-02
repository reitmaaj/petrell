"""Frozen observations from the original engines, for tests only."""
import json
from pathlib import Path


def fixture(game):
    path = Path(__file__).resolve().parents[1] / "fixtures/petrell-behavior-0.2.json"
    return json.loads(path.read_text(encoding="utf-8"))[game]


def assert_nim(testcase, engine):
    """Match both observers, all legal edges and the finite rejection corpus."""
    from petrell.mechanics import Inconclusive, MechanicsError

    graph = fixture("nim")
    rows = {r["id"]: r for r in graph["states"]}
    states = {graph["initial"]: engine.initialize()}
    pending = [graph["initial"]]
    for key in pending:
        row, state = rows[key], states[key]
        saved = json.loads(json.dumps(engine.snapshot(state)))
        testcase.assertEqual(engine.restore(saved), state, key)
        testcase.assertEqual(engine.turn(state), row["turn"], key)
        v = row["public_view"]
        expected = [v["actor"], ["t"] * v["tokens"], v["winner"] or []]
        for actor in ("white", "black"):
            testcase.assertEqual(engine.observe(state, actor), expected, key)
            menu = list(engine.decisions(state, actor))
            testcase.assertEqual(menu, row["menus"][actor], key)
            testcase.assertCountEqual(
                menu, [e["move"] for e in row["edges"] if e["actor"] == actor], key)
        for edge in row["edges"]:
            after = engine.advance(state, edge["actor"], edge["move"])
            target = edge["to"]
            if target not in states:
                states[target] = after
                pending.append(target)
            testcase.assertEqual(after, states[target], (key, edge))
        for bad in row["reject"]:
            with testcase.assertRaises(MechanicsError, msg=(key, bad)) as error:
                engine.advance(state, bad["actor"], bad["move"])
            testcase.assertNotIsInstance(error.exception, Inconclusive)
        testcase.assertEqual(engine.snapshot(state), saved, key)

    testcase.assertEqual(states.keys(), rows.keys())
    testcase.assertEqual(len(set(states.values())), 10)
    testcase.assertEqual(sum(len(r["edges"]) for r in rows.values()), 14)
    testcase.assertEqual(sum(len(r["reject"]) for r in rows.values()), 46)
