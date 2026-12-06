"""Persistent strategies, distinct from purposes and predicted action paths.

Strategies express constraints and preferences on admissible choices.
They never manufacture world transitions.
"""
from dataclasses import dataclass
from petrell import Atom

@dataclass(frozen=True)
class Strategy:
    purpose: str
    target: str
    approach: str

def choose_strategy(state, actor, purpose, previous):
    if purpose is None:
        return None
    if previous and (previous.purpose, previous.target) == (purpose.name, purpose.target):
        return previous
    approach = {
        "honour": "withhold_service",
        "revenge": "prepare_and_confront",
        "mourning": "acknowledge_loss",
        "burial": "recover_and_honour",
        "liberation": "petition_and_negotiate",
        "aid": "secure_permission",
        "war": "defend_or_advance",
    }.get(purpose.name, "pursue")
    return Strategy(purpose.name, purpose.target, approach)

def adjustment(strategy, actor, state, event):
    if strategy is None:
        return 0
    _, verb, target = event
    approach = strategy.approach
    if approach == "withhold_service":
        if verb in ("withdraw", "petition", "reject", "delegate"):
            return 5
        if verb in ("advance", "defend", "aristeia", "accept"):
            return -6
    elif approach == "prepare_and_confront":
        if verb in ("lose_armour", "request_armour", "receive_armour", "return_to_battle"):
            return 6
        if verb == "avenge" and target == strategy.target:
            return 8
    elif approach == "acknowledge_loss":
        if verb == "mourn":
            return 8
    elif approach == "recover_and_honour":
        if verb in ("recover_body", "ransom", "bury") and (target == strategy.target or verb == "ransom"):
            return 6
    elif approach == "petition_and_negotiate":
        if verb == "supplicate":
            return 6
    elif approach == "secure_permission":
        if verb in ("seek_aid", "distract", "assist"):
            return 5
    return 0
