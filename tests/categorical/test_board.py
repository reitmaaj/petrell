import unittest

from petrell.categorical.board import expand_board, render_board
from petrell.categorical.game import Observation
from petrell.categorical.schema import SpecificationError


def raw():
    return {"types": {"Agent": ["a"], "Ground": ["plain", "hill"],
                      "Kind": ["foot"]}, "fields": {}, "decisions": {},
            "board": {"rows": ["ph", "pp"],
                      "legend": {"p": {"ground": "plain", "cost": 1, "height": 0},
                                 "h": {"ground": "hill", "cost": 3, "height": 2}},
                      "objectives": ["h01_00"], "sensor_radius": {"foot": 1}}}


class BoardTests(unittest.TestCase):
    def test_hex_adjacency_and_weighted_distance(self):
        spec = expand_board(raw(), 100000)
        zones = spec["types"]["Zone"]
        n = len(zones)

        def at(field, a, b):
            return spec["fields"][field]["initial"][zones.index(a) * n + zones.index(b)]

        self.assertTrue(at("adjacent", "h01_00", "h00_01"))
        self.assertFalse(at("adjacent", "h00_00", "h01_01"))
        self.assertEqual(at("distance", "h01_00", "h00_00"), "3")
        self.assertEqual(at("distance", "h00_00", "h01_00"), "1")
        self.assertNotIn("board", spec)

    def test_reject_disconnected(self):
        spec = raw()
        spec["board"]["rows"] = ["p.p"]
        spec["board"]["objectives"] = []
        with self.assertRaises(SpecificationError):
            expand_board(spec, 100000)

    def test_map_only_uses_reports(self):
        observation = Observation("a", 0, ('report_position("a","u","h00_00")',
                                           'report_contact("a","u",false)',
                                           'position("secret","h01_00")'))
        output = render_board(raw()["board"], observation)
        self.assertIn("01?", output)
        self.assertIn("last seen", output)
        self.assertNotIn("secret", output)
