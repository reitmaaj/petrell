import json
import unittest
from dataclasses import replace

from petrell.categorical.game import Decision, Event, Observation, Snapshot
from petrell.categorical.presentation import make_frame
from petrell.categorical.replay import ReplayStep, display_step
from petrell.presentation.http import ModelError
from petrell.presentation.presenter import split_requests


class Model:
    def encode(self, payload):
        return json.dumps(payload).encode("utf-8")


class EventFactsTests(unittest.TestCase):
    def setUp(self):
        self.before = Snapshot(0, ())
        self.after = Snapshot(1, ())
        command = Decision("attila", "advance_to", (
            ("commander", "attila"), ("u", "gepid_reserve"),
            ("to", "h04_03")))
        self.event = Event(command, "ordered", True, self.before,
                           self.after, None, ("ally",))
        self.expected = (
            'event("e1","advance_to","attila")',
            'argument("e1","commander","attila")',
            'argument("e1","u","gepid_reserve")',
            'argument("e1","to","h04_03")',
            'outcome("e1","ordered")',
        )

    def test_flat_facts_and_visibility(self):
        self.assertEqual(self.event.visible_to("attila"), self.expected)
        self.assertEqual(self.event.visible_to("ally"), self.expected)
        self.assertEqual(self.event.visible_to("enemy"), ())
        hidden = replace(self.event, revealed=False, audience=())
        self.assertEqual(hidden.visible_to("attila"),
                         self.expected[:-1] + ('attempted("e1")',))
        self.assertEqual(hidden.visible_to("ally"), ())
        public = replace(self.event, revealed="public", audience=())
        self.assertEqual(public.visible_to("enemy"), self.expected)

    def test_visible_ids_and_duplicate_occurrences(self):
        hidden = replace(self.event,
                         command=Decision("enemy", "secret", ()),
                         audience=())
        frame = make_frame(Observation("ally", 3, ()),
                           events=(hidden, self.event, hidden, self.event))
        second = tuple(f.replace('"e1"', '"e2"', 1) for f in self.expected)
        self.assertEqual(frame.derived, self.expected + second)
        self.assertNotIn("secret", str(frame.payload()))

    def test_scalar_values_preserved(self):
        value = 'quoted "text" and (parentheses)\\path'
        command = Decision("attila", "test", (("value", value), ("flag", True)))
        event = replace(self.event, command=command)
        records = event.visible_to("attila")
        args = [json.loads("[" + fact.partition("(")[2][:-1] + "]")
                for fact in records if fact.startswith("argument(")]
        self.assertEqual(args, [["e1", "value", value], ["e1", "flag", True]])

    def test_symbolic_replay(self):
        lines = []
        step = ReplayStep(2, Observation("attila", 0, ()),
                          Observation("attila", 1, ()), self.event)
        display_step(step, lines.append)
        self.assertEqual(tuple(line.strip() for line in lines[1:]), self.expected)
        lines.clear()
        step = replace(step, before=Observation("enemy", 0, ()),
                       after=Observation("enemy", 1, ()))
        display_step(step, lines.append)
        self.assertEqual(lines, ["2. Observation update"])

    def test_event_groups_are_not_split(self):
        frame = make_frame(Observation("attila", 2, ()),
                           events=(self.event, self.event))
        payload = frame.payload()
        model = Model()
        single = dict(payload, partial=True, derived=frame.derived[:5])
        limit = len(model.encode(single))
        chunks = split_requests(model, payload, limit, 10)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(tuple(chunks[0][0]["derived"]), frame.derived[:5])
        self.assertEqual(tuple(chunks[1][0]["derived"]), frame.derived[5:])
        with self.assertRaises(ModelError):
            split_requests(model, payload, limit - 1, 10)
