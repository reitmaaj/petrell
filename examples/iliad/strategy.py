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

def choose_strategy(state, actor, purpose, previous, portfolio=(), values=None):
    if purpose is None:
        return None
    approach = {
        "honour": "withhold_service",
        "revenge": "prepare_and_confront",
        "mourning": "acknowledge_loss",
        "burial": "recover_and_honour",
        "liberation": "petition_and_negotiate",
        "aid": "secure_permission",
        "war": "defend_or_advance",
        "protect": "protect_companion",
        "family": "preserve_family",
        "mercy": "relinquish_claim",
    }.get(purpose.name, "pursue")
    if purpose.name == "honour":
        duty = max((p.strength for p in portfolio if p.name in ("war","protect")),default=0)
        threatened = bool(state.get(Atom("front",("ships",)),0))
        offered = any(a.name=="offer" and a.args[1]==actor for a in state)
        compassion = values.weight(actor,"compassion") if values else 0
        if offered and duty+compassion+(4 if threatened else 0) >= purpose.strength:
            approach = "negotiate_restitution"
        elif threatened and duty >= purpose.strength-3:
            approach = "limited_assistance"
    candidate = Strategy(purpose.name, purpose.target, approach)
    return previous if previous == candidate else candidate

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
    elif approach == "negotiate_restitution":
        return 6 if verb == "accept" else -4 if verb == "reject" else 0
    elif approach == "limited_assistance":
        return 6 if verb == "delegate" else -3 if verb == "advance" else 0
    elif approach == "protect_companion":
        return 5 if verb in ("relieve","delegate","recover_body") else 0
    elif approach == "preserve_family":
        return 5 if verb == "heed_family" else 0
    elif approach == "relinquish_claim":
        return 6 if verb == "release_body" else -4 if verb == "refuse_ransom" else 0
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
