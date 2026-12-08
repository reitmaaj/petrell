"""Generic selection of declaratively specified strategies."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Strategy:
    purpose: str
    target: str
    approach: str

def choose_strategy(snapshot, actor, purpose, previous):
    if purpose is None:
        return None
    candidates = [(a.args[4],a.args[3]) for a in snapshot.derived
                  if a.name == "strategy_candidate"
                  and a.args[:3] == (actor,purpose.name,purpose.target)]
    if not candidates:
        return None
    candidate = Strategy(purpose.name,purpose.target,max(candidates)[1])
    return previous if previous == candidate else candidate

def adjustment(strategy, event, bonuses, target_bonuses):
    if strategy is None:
        return 0
    key = strategy.approach,event[1]
    return bonuses.get(key,0) + (target_bonuses.get(key,0) if event[2] == strategy.target else 0)
