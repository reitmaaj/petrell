"""Selection authority for committed transitions, independent of event actor.

World outcomes bypass character deliberation. A world event can name a
character without granting that character authority over its occurrence.
"""
from random import Random

WORLD = frozenset({
    "prevail", "win_duel", "force_back", "resist_push", "hold_ground",
    "ward_spear", "recover_footing", "notice_fear", "learn_death",
    "lose_armour", "suffer_losses", "breach", "counterattack",
    "end_operation", "suspend_operation", "interrupt_duel",
    "withdraw_host", "cease_fighting", "fulfil_promise", "abandon_operation",
    "slay", "avenge", "aristeia",
})
# Some outcomes (notably a divine rescue) admit a genuine intervention.
# Its absence is resolved separately, rather than a mortal choosing victory.
REACTION = frozenset({"rescue"})
LABELS = {
    "try_push": "Try to drive {target} backwards",
    "cast_spear": "Cast your spear at {target}",
    "strike_shield": "Strike {target}'s shield",
    "close_distance": "Close with {target}",
    "propose_cessation": "Ask {target} to end the duel",
    "accept_cessation": "Accept {target}'s offer to end the duel",
    "reject_cessation": "Refuse {target}'s offer to end the duel",
    "end_exchange": "Bring the conversation with {target} to a close",
    "pass": "Let {target} speak",
    "recall": "Say: {target}",
    "accuse": "Reproach them: {target}",
    "justify": "Explain: {target}",
    "acknowledge": "Acknowledge {target}'s words",
    "visit_family": "Visit {target}",
    "remove": "Remove your {target}",
    "embrace": "Embrace {target}",
    "resume_duty": "Return to your duty despite {target}'s plea",
    "heed_family": "Stay with {target}",
    "challenge": "Challenge {target} to single combat",
    "accept_duel": "Accept {target}'s challenge",
    "decline_duel": "Decline {target}'s challenge",
    "continue_duel": "Press on against {target}",
    "attempt_vengeance": "Attack {target} to avenge your companion",
    "attempt_slay": "Attack {target}",
    "attempt_aristeia": "Launch an assault against {target}",
}

def authority(event):
    verb = event[1]
    if verb in WORLD:
        return "world"
    if verb in REACTION:
        return "reaction"
    return "character"

def label(event):
    _,verb,target = event
    target = target.replace("_"," ")
    if verb not in ("recall","accuse","justify"):
        target = target.capitalize()
    return LABELS.get(verb,verb.replace("_"," ").capitalize()+" {target}").format(target=target)

class Resolver:
    """Separate seeded selection of admissible world outcomes."""
    def __init__(self,seed):
        self.rng = Random(seed ^ 0xA6E17)
    def choose(self,options,decision):
        # Deduplicate equivalent labelled outcomes before sampling.
        groups = {}
        for t in options:
            groups.setdefault(decision(t),[]).append(t)
        key = self.rng.choice(sorted(groups))
        return self.rng.choice(sorted(groups[key],key=str))

def world_options(options,decision):
    return tuple(t for t in options if authority(decision(t))=="world")
