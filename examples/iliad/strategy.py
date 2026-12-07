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

def adjustment(strategy, event, bonuses):
    return bonuses.get((strategy.approach,event[1]),0) if strategy else 0
