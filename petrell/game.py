"""World/brain scheduling as a specialization of the component network."""
from .network import Network, Policy, first, maximal_batch, parallel_policy


class Game:
    def __init__(self, world, brains):
        if 'world' in brains:
            raise ValueError('invalid player name')
        docs = {'world': world, **brains}
        channels = [(p, 'world') for p in brains] + [('world', p) for p in brains]
        self.network = Network(docs, channels)
        self.players = tuple(n for n in self.network.names if n != 'world')
        self._world_phase = None

    def state(self, component):
        if component == 'world' and self._world_phase is not None:
            return self._world_phase.state(component)
        return self.network.state(component)

    def derived(self, component):
        if component == 'world' and self._world_phase is not None:
            return self._world_phase.derived(component)
        return self.network.derived(component)

    def options(self, component):
        if component == 'world' and self._world_phase is not None:
            return self._world_phase.options(component)
        return self.network.options(component)

    def step(self, component, transition):
        """Manual immediate single-component superstep."""
        if self._world_phase is not None:
            raise ValueError('resume world resolution before manual steps')
        if transition not in self.options(component):
            raise ValueError('not an enabled local transition')
        self.network.superstep((component,), policies={component: Policy(lambda *args: transition)})

    def world_phase(self, budget, select=first):
        """Resolve local waves; publish responses only at world quiescence."""
        if budget < 0:
            raise ValueError('negative budget')
        if self._world_phase is None:
            self._world_phase = self.network.begin(('world',))
        phase = self._world_phase
        try:
            count = phase.advance('world', parallel_policy(budget, select))
            if not phase.options('world'):
                phase.commit()
                self._world_phase = None
            return count
        except BaseException:
            phase.abort()
            self._world_phase = None
            raise

    def round(self, select_player, world_budget=100, select_world=first, *, brain_budget=1):
        """Commit all brains together, then resolve the world in another superstep."""
        if brain_budget <= 0 or world_budget < 0:
            raise ValueError('invalid brain or world budget')
        if self._world_phase is not None or self.options('world'):
            raise ValueError('world must quiesce before brain turns')
        policy = Policy(select_player, brain_budget)
        self.network.superstep(self.players, policies=dict.fromkeys(self.players, policy))
        return self.world_phase(world_budget, select_world)
