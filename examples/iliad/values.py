"""Experience-dependent value appraisal, independent of plot identity.

Values are bounded integer preferences, not assertions about human psychology.
Only committed events update them; prospective choices never do.
"""
from dataclasses import dataclass
from petrell import Atom

@dataclass(frozen=True)
class Change:
    actor: str
    value: str
    before: int
    after: int
    reason: str

class Values:
    def __init__(self):
        self.weights = {}

    def weight(self, actor, value):
        return self.weights.get((actor,value), 0)

    def observe(self, before, after, event):
        actor, verb, target = event
        changes = []
        def adjust(p,v,delta,reason):
            if after.get(Atom("life",(p,"dead")),0):
                return
            old = self.weight(p,v)
            new = max(-8,min(8,old+delta))
            if old != new:
                self.weights[p,v] = new
                changes.append(Change(p,v,old,new,reason))
        if verb == "seize":
            adjust(target,"honour",3,"public dispossession")
        elif verb == "learn_death":
            adjust(actor,"revenge",4,"loss of companion")
            adjust(actor,"compassion",2,"experience of loss")
            adjust(actor,"honour",-2,"cost of conflict")
        elif verb == "ransom":
            # A bereaved defender confronting another bereaved person.
            if before.get(Atom("mourning",(target,)),0):
                adjust(target,"compassion",4,"shared bereavement")
                adjust(target,"revenge",-2,"shared bereavement")
        elif verb == "release_body":
            adjust(actor,"compassion",2,"enacted mercy")
            adjust(actor,"revenge",-2,"enacted mercy")
        elif verb == "accept":
            adjust(actor,"honour",-2,"accepted restitution")
        elif verb == "avenge":
            adjust(actor,"revenge",-3,"vengeance fulfilled")
        return tuple(changes)

    def adjustment(self, event):
        actor,verb,_ = event
        w = lambda v:self.weight(actor,v)
        if verb in ("release_body","accept","heed_family"):
            return w("compassion")
        if verb == "refuse_ransom":
            return -w("compassion")
        if verb in ("withdraw","reject","petition"):
            return w("honour")
        if verb in ("avenge","return_to_battle","request_armour"):
            return w("revenge")
        return 0
