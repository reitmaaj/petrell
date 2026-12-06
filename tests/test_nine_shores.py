"""Rule-level regression tests and open-world scenario invariants."""
from collections import Counter
import json
from random import Random
import unittest

from examples.nine_shores.__main__ import replay
from examples.nine_shores.scenario import ROOT, PLAYER, action_menu, load_game, rows, turn, world_policy
from petrell import Atom, parse, format_document


CIV = {'ash', 'ford', 'reeds', 'goldfields', 'thunder'}
DEEDS = ('slayer', 'giver', 'peace', 'keeper', 'raider', 'breaker', 'pilgrim')
SEASONS = ('autumn', 'winter', 'spring', 'summer')


def one(game, predicate):
    value, = rows(game, predicate)
    return value


class NineShoresTests(unittest.TestCase):
    def start(self, seed=0):
        game = load_game()
        policy = world_policy(seed)
        self.assertEqual(game.world_phase(100, policy), 1)
        self.check(game, 0)
        return game, policy

    def check(self, game, ticks):
        state = game.state('world')
        self.assertTrue(all(n == 1 for n in state.values()))
        self.assertFalse(game.options('world'))
        self.assertFalse(any(a.name in ('todo', 'done', 'recv', 'send') for a in state))
        loc, hp, gold, supplies, favour = one(game, 'hero')
        self.assertTrue(0 <= hp <= 8 and 0 <= gold <= 6 and
                        0 <= supplies <= 8 and 0 <= favour <= 3)
        self.assertEqual(one(game, 'season'), (SEASONS[ticks % 4],))
        self.assertEqual(one(game, 'stage'), ('plan' if hp else 'ended',))
        villages = {r[0]: r[1:] for r in rows(game, 'village')}
        self.assertEqual(len(villages), 9)
        for l, (stock, force, wealth, grievance, pact) in villages.items():
            self.assertTrue(0 <= stock <= 12 and 0 <= force <= 6 and 0 <= wealth <= 6)
            self.assertIn(grievance, CIV | {'none', 'hero'})
            self.assertIn(pact, ('free', 'sworn', 'called', 'fulfilled', 'broken'))
            if l not in CIV:
                self.assertEqual((stock, force, wealth, grievance, pact), (0, 0, 0, 'none', 'free'))
        self.assertEqual(len(rows(game, 'beast')), 9)
        self.assertEqual(len(rows(game, 'report')), 9)
        self.assertEqual(len(rows(game, 'scourge')), 9)
        self.assertEqual(len(rows(game, 'deed')), 7)
        self.assertEqual(len(rows(game, 'song')), 63)
        local = game.state(PLAYER)
        views = [a for a in local if a.name == 'recv']
        self.assertEqual(len(views), 1)
        view, = views
        self.assertEqual(view.args[:2], ('world', 'view'))
        self.assertEqual(view.args[2:7], (loc, hp, gold, supplies, favour))
        self.assertEqual(view.args[7:12], villages[loc])
        creature = next(r for r in rows(game, 'beast') if r[0] == loc)
        self.assertEqual(view.args[12:14], creature[1:])
        self.assertEqual(view.args[15], SEASONS[ticks % 4])
        songs = {(l, d): status for l, d, status in rows(game, 'song')}
        self.assertEqual(view.args[-14:-7], tuple(songs[loc, d] for d in DEEDS))
        deeds = dict(rows(game, 'deed'))
        self.assertEqual(view.args[-7:], tuple(deeds[d] for d in DEEDS))
        self.assertFalse(any(a.name in ('village', 'beast', 'song', 'deed', 'hero') for a in local))
        expected = {a.args for a in game.derived('world') if a.name == 'legal'}
        actual = action_menu(game.options(PLAYER))
        self.assertEqual(set(actual), expected)
        if hp:
            self.assertIn(('wait', 'self'), actual)
        else:
            self.assertFalse(actual)
            self.assertEqual(len(game.options(PLAYER)), 1)

    def test_parse_print_and_map(self):
        for name in ('world.pmr', 'brain.pmr'):
            doc = parse((ROOT / name).read_text(encoding='utf-8'))
            canonical = format_document(doc)
            self.assertEqual(format_document(parse(canonical)), canonical)
        game, _ = self.start()
        self.assertEqual(len(rows(game, 'place')), 9)
        self.assertEqual({a[0] for a in rows(game, 'settled')}, CIV)
        self.assertEqual(len(rows(game, 'chief')), 5)
        self.assertEqual(len(rows(game, 'champion')), 5)
        self.assertEqual(len(rows(game, 'skald')), 5)
        self.assertEqual(sum(r[2] > 0 for r in rows(game, 'beast')), 4)
        self.assertEqual(len(rows(game, 'sacred_site')), 2)
        edges = {a.args for a in game.derived('world') if a.name == 'adjacent'}
        reached = {'ash'}
        while True:
            new = reached | {b for a, b in edges if a in reached}
            if new == reached:
                break
            reached = new
        self.assertEqual(len(reached), 9)

    def test_gift_changes_autonomous_history(self):
        idle, p = self.start()
        kind, q = self.start()
        turn(idle, ('wait', 'self'), p)
        turn(kind, ('gift', 'ash'), q)
        self.check(idle, 1)
        self.check(kind, 1)
        self.assertIn(('ash', 'raid', 'ford'), rows(idle, 'report'))
        self.assertNotIn(('ash', 'raid', 'ford'), rows(kind, 'report'))
        self.assertIn(('giver', 'known'), rows(kind, 'deed'))
        self.assertIn(('ash', 'giver', 'known'), rows(kind, 'song'))
        self.assertNotIn(('giver', 'known'), rows(idle, 'deed'))

    def test_oath_aid_and_fulfilment(self):
        game, policy = self.start()
        for i, action in enumerate((('swear', 'ash'), ('call', 'ash'), ('honor', 'ash')), 1):
            turn(game, action, policy)
            self.check(game, i)
        ash = next(r for r in rows(game, 'village') if r[0] == 'ash')
        self.assertEqual(ash[-1], 'fulfilled')
        self.assertIn(('keeper', 'known'), rows(game, 'deed'))
        self.assertNotIn(('call', 'ash'), action_menu(game.options(PLAYER)))
        self.assertNotIn(('break', 'ash'), action_menu(game.options(PLAYER)))

    def test_illegal_actions_do_not_advance_time(self):
        game, policy = self.start()
        before = game.state('world')
        epoch = game.network.epoch
        for action in (('move', 'barrow'), ('hunt', 'boar'), ('break', 'ash'),
                       ('offer', 'ancestor'), ('invented', 'none')):
            with self.subTest(action=action), self.assertRaises(ValueError):
                turn(game, action, policy)
        self.assertEqual(game.state('world'), before)
        self.assertEqual(game.network.epoch, epoch)

    def run_recording(self, name):
        game = load_game()
        actions = json.loads((ROOT / (name + '.json')).read_text(encoding='utf-8'))
        history = []
        def check(i, g):
            self.check(g, i)
            history.append((one(g, 'hero'), rows(g, 'report')))
        replay(game, actions, world_policy(), write=lambda _: None, on_turn=check)
        self.assertEqual(len(history), len(actions))
        return game, history

    def test_peacemaker_replay(self):
        game, history = self.run_recording('peacemaker')
        self.assertEqual(one(game, 'hero'), ('ash', 4, 1, 0, 0))
        self.assertIn(('ironwood', 'boar', 0), rows(game, 'beast'))
        self.assertEqual({d for d, s in rows(game, 'deed') if s == 'known'},
                         {'peace', 'slayer', 'giver', 'keeper'})
        self.assertEqual({(l, d) for l, d, s in rows(game, 'song') if s == 'known'},
                         {(l, d) for l in CIV for d in ('peace', 'slayer', 'giver', 'keeper')})
        self.assertEqual(next(r for r in rows(game, 'village') if r[0] == 'ash')[-1], 'fulfilled')
        self.assertTrue(any(r[1] == 'raid' for _, reports in history for r in reports))
        self.assertTrue(any(r[1] == 'trade' for _, reports in history for r in reports))
        self.assertTrue(action_menu(game.options(PLAYER)))

    def test_raider_replay_ends_in_death(self):
        game, history = self.run_recording('raider')
        self.assertEqual(len(history), 9)
        self.assertEqual(one(game, 'hero'), ('thunder', 0, 2, 2, 0))
        self.assertEqual(next(r for r in rows(game, 'village') if r[0] == 'ash')[-1], 'broken')
        self.assertEqual({d for d, s in rows(game, 'deed') if s == 'known'}, {'breaker', 'raider'})
        self.assertIn(('ash', 'vengeance', 'hero'), history[1][1])
        self.assertEqual(game.state(PLAYER)[Atom('game_over', ('fallen',))], 1)
        self.assertFalse(game.options(PLAYER))

    def test_wanderer_replay_divine_favour_and_fatal_hunt(self):
        game, history = self.run_recording('wanderer')
        self.assertEqual(len(history), 12)
        self.assertEqual(history[1][0], ('godstone', 8, 1, 1, 1))
        self.assertEqual(history[3][0], ('frost', 7, 1, 0, 0))
        self.assertEqual(one(game, 'hero'), ('barrow', 0, 1, 7, 0))
        self.assertEqual({r[1] for r in rows(game, 'beast') if r[1] != 'none' and r[2] == 0},
                         {'giant', 'boar', 'draugr'})
        self.assertEqual(game.state(PLAYER)[Atom('game_over', ('fallen',))], 1)
        self.assertFalse(any(s == 'known' for _, _, s in rows(game, 'song')))

    def test_long_open_world_without_growth(self):
        game, policy = self.start()
        count = sum(game.state('world').values())
        brain_count = sum(game.state(PLAYER).values())
        for i in range(1, 65):
            turn(game, ('wait', 'self'), policy)
            self.check(game, i)
            self.assertEqual(sum(game.state('world').values()), count)
            self.assertEqual(sum(game.state(PLAYER).values()), brain_count)
        self.assertEqual(one(game, 'hero')[1], 8)
        self.assertIn(('move', 'ford'), action_menu(game.options(PLAYER)))

    def test_random_legal_play_multiple_arbitration_seeds(self):
        for seed in range(1, 4):
            game, policy = self.start(seed)
            rng = Random(400+seed)
            for i in range(1, 41):
                menu = action_menu(game.options(PLAYER))
                if not menu:
                    break
                turn(game, rng.choice(sorted(menu)), policy)
                self.check(game, i)

    def test_local_reputation_spreads_without_global_observations(self):
        game, policy = self.start()
        turn(game, ('gift', 'ash'), policy)
        self.assertIn(('ash', 'giver', 'known'), rows(game, 'song'))
        # News uses the pre-wave support; the first gift cannot instantly
        # appear at all distant settlements.
        self.assertNotIn(('goldfields', 'giver', 'known'), rows(game, 'song'))
        for _ in range(5):
            turn(game, ('wait', 'self'), policy)
        self.assertEqual({l for l, d, s in rows(game, 'song') if d == 'giver' and s == 'known'}, CIV)


if __name__ == '__main__':
    unittest.main()
