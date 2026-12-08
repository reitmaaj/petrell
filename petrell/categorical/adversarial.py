"""Provider-independent search over the authoritative declarative model.

Only deterministic perfect-information two-player models may opt in.
Hypothetical execution shares Game's semantics but never records an event,
consumes RNG, creates a committed path, or issues a Decision handle.
"""
from math import prod
from cat89 import search_game
from .game import InvalidTransition


class Adversarial:
    def __init__(self, game, *, provider="native", depth=4, simulations=256, seed=0,
                 backend="native"):
        if game.spec.search is None:
            raise ValueError("game does not declare search semantics")
        self.game = game
        self.limit, self.wins, self.features, _ = game.spec.search
        self.provider = provider
        self.depth = depth
        self.simulations = simulations
        self.seed = seed
        self.scale = 1 + sum(abs(w) for _, w in self.features)
        self.offsets = []
        total = 0
        for rule in game.spec.rules:
            self.offsets.append(total)
            total += prod(game.spec.size(t) for _, t in rule.params)
        if not 0 < total <= 2147483647:
            raise ValueError("search action-space bound exceeds provider range")
        self.action_count = total
        if backend not in ("native", "callback"):
            raise ValueError("unknown search-model backend")
        self.program = None
        if backend == "native":
            from .native_game import Compiler
            self.program = Compiler(game.spec).compile()

    def action_id(self, ri, row):
        value = 0
        for k, t in self.game.spec.rules[ri].params:
            value = value * self.game.spec.size(t) + row[k]
        return self.offsets[ri] + value

    def instances(self, state):
        evaluator = self.game._evaluator(state)
        if self.game._violations(evaluator):
            raise InvalidTransition("speculative state violates invariant")
        return {self.action_id(ri, row): (rule, row)
                for ri, rule, row in self.game._instances(evaluator)}

    def player(self, state):
        if self.game.finished(state):
            return None
        if state.revision >= self.limit:
            raise InvalidTransition("declared game-length bound exceeded")
        return self.game._controller(self.game._evaluator(state))

    def actions(self, state):
        return tuple(sorted(self.instances(state)))

    def child(self, state, action):
        g = self.game
        evaluator = g._evaluator(state)
        try:
            rule, row = self.instances(state)[action]
        except KeyError as exc:
            raise InvalidTransition("illegal hypothetical action") from exc
        outcomes = g._outcomes(evaluator, rule, row)
        if len(outcomes) != 1:
            raise InvalidTransition("search requires one enabled outcome")
        successor = g._apply(state, evaluator, outcomes[0][1], row, evaluated=True)
        invalid = g._violations(successor)
        if invalid:
            raise InvalidTransition("hypothetical outcome violates invariant: " + invalid[0])
        return g._snapshot(successor.values, state.revision + 1)

    def returns(self, state):
        evaluator = self.game._evaluator(state)
        winners = tuple(bool(evaluator.scalar(expr)) for expr in self.wins)
        if all(winners):
            raise InvalidTransition("both players declared winners")
        value = int(winners[0]) - int(winners[1])
        return value, -value

    def evaluate(self, state):
        evaluator = self.game._evaluator(state)
        value = sum(weight for condition, weight in self.features
                    if evaluator.scalar(condition)) / self.scale
        return value, -value

    def choose(self, state, menu):
        g = self.game
        if not menu:
            raise InvalidTransition("empty search menu")
        handles = {}
        for command in menu:
            ri, _, row = g._choice(state, command)
            handles[self.action_id(ri, row)] = command
        if set(handles) != set(self.actions(state)):
            raise InvalidTransition("search requires the complete controller menu")
        if self.program is not None:
            if set(handles) != set(self.program.actions(state.values, state.revision)):
                raise InvalidTransition("native/reference root menu mismatch")
            result = self.program.search(state.values, state.revision,
                                         provider=self.provider, depth=self.depth,
                                         simulations=self.simulations, seed=self.seed)
            # Verify the selected successor against the existing authoritative
            # interpreter before returning the original issued command.
            expected = self.child(state, result.action)
            actual = self.program.child(state.values, state.revision, result.action)
            if actual != (expected.values, expected.revision):
                raise InvalidTransition("native/reference successor mismatch")
            return handles[result.action], result
        old_state, old_evaluator = g._cached_state, g._cached_evaluator
        try:
            result = search_game(
                initial=g.initial_state(), root=state, player=self.player,
                actions=self.actions, child=self.child, returns=self.returns,
                evaluate=self.evaluate, player_count=2, action_count=self.action_count,
                max_length=self.limit, provider=self.provider,
                depth=0 if self.provider == "mcts" else self.depth,
                simulations=self.simulations if self.provider == "mcts" else 0,
                seed=self.seed if self.provider == "mcts" else 0)
        finally:
            g._cached_state, g._cached_evaluator = old_state, old_evaluator
        return handles[result.action], result
