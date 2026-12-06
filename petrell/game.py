"""Single-threaded communicating PMR instances; no shared fact store."""
from collections import Counter
from .pmr import Atom, apply, infer


class Game:
    def __init__(self, world, brains):
        if 'world' in brains or not all(isinstance(p, str) and p for p in brains):
            raise ValueError('invalid player name')
        docs = {'world': world, **brains}
        self.players = tuple(sorted(brains))
        self._states = {p: Counter(d.facts) for p, d in docs.items()}
        self._rules = {p: d.rules for p, d in docs.items()}
        if any(a.name == 'send' for s in self._states.values() for a in s):
            raise ValueError('initial send facts are not supported')

    def state(self, component):
        return self._states[component].copy()

    def options(self, component):
        return tuple(infer(self._states[component], self._rules[component]))

    def step(self, component, transition):
        if transition not in self.options(component):
            raise ValueError('not an enabled local transition')
        local = apply(self._states[component], transition)
        deliveries = {}
        for atom, count in list(local.items()):
            if atom.name != 'send':
                continue
            if len(atom.args) < 2:
                raise ValueError('send requires destination and topic')
            dest, topic, *payload = atom.args
            if (not isinstance(dest, str) or not isinstance(topic, str)
                    or dest not in self._states or dest == component
                    or (component != 'world' and dest != 'world')):
                raise ValueError('invalid message route')
            inbox = deliveries.setdefault(dest, Counter())
            inbox[Atom('recv', (component, topic, *payload))] += count
            del local[atom]
        # Validate all outgoing messages before committing any changes.
        self._states[component] = local
        for dest, inbox in deliveries.items():
            self._states[dest].update(inbox)

    def world_phase(self, budget, select=lambda options: options[0]):
        """Bounded resolution. Return number of world transitions executed."""
        if budget < 0:
            raise ValueError('negative budget')
        for i in range(budget):
            options = self.options('world')
            if not options:
                return i
            self.step('world', select(options))
        return budget

    def round(self, select_player, world_budget=100, select_world=lambda opts: opts[0]):
        """Each player chooses once from a private menu, then resolve world."""
        for p in self.players:
            options = self.options(p)
            if options:
                chosen = select_player(p, self.state(p), options)
                if chosen is not None:
                    self.step(p, chosen)
        return self.world_phase(world_budget, select_world)
