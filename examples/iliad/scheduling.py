"""Activity-level scheduling over admissible PMR transitions.

Open encounters and operations receive a finite uninterrupted quantum.
Aging of other eligible activity classes prevents ordinary combat from
starving social and divine initiatives. No narrative score enters scheduling.
"""
from collections import defaultdict

LOCAL = frozenset(("encounter","noticed_fear","comfort_ready","exchanged",
                   "family_plea","challenge","duel","duel_danger","truce_offer",
                   "command_request","operation","exposed"))
ATOMIC = frozenset(("challenge","duel","duel_danger","exposed",
                    "encounter","exchanged","family_plea","noticed_fear",
                    "comfort_ready","command_request"))
MILITARY = frozenset(("begin_assault","begin_counterattack","press_assault",
                      "press_counterattack","suffer_losses","end_operation",
                      "breach","counterattack","burn_ships","withdraw_host",
                      "cease_fighting","suspend_operation","resume_operation","abandon_operation"))

def activity(t, decision):
    actor,verb,target = decision(t)
    for a in (*t.lhs,*t.rhs):
        if a.name in ("encounter","exchanged","challenge","duel","duel_danger",
                      "family_plea","truce_offer","command_request","exposed"):
            return ("meeting",*sorted(a.args[:2]))
        if a.name == "operation":
            return ("operation",a.args[0])
        if a.name in ("noticed_fear","comfort_ready"):
            return ("meeting",*sorted(a.args[2:4]))
    if verb in MILITARY:
        return ("military",)
    return ("initiative",actor,verb)

class Scheduler:
    def __init__(self, quantum=8):
        self.quantum = quantum
        self.age = defaultdict(int)
        self.current = None
        self.steps = 0

    def options(self, options, decision):
        groups = defaultdict(list)
        for t in options:
            groups[activity(t,decision)].append(t)
        if not groups:
            return ()
        for key in tuple(self.age):
            if key not in groups:
                del self.age[key]
        for key in groups:
            self.age[key] += 1
        local = {k:v for k,v in groups.items()
                 if any(any(a.name in LOCAL for a in t.lhs) for t in v)}
        # A bounded encounter is one local interval of simulated time.
        # Never preempt its enabled continuation merely because a scheduling
        # quantum elapsed. Actual interruption rules remain in the menu.
        if self.current in local:
            current = local[self.current]
            continuation = [t for t in current
                            if any(a.name in ATOMIC for a in t.lhs)]
            if continuation:
                return tuple(continuation)
            if self.steps < self.quantum:
                return tuple(current)
        candidates = local or groups
        # After a quantum, allow an old eligible initiative to compete.
        if self.steps >= self.quantum or not local:
            candidates = groups
        key = max(candidates,key=lambda k:(self.age[k],k[0] not in ("military","operation"),k))
        return tuple(groups[key])

    def commit(self, transition, decision):
        key = activity(transition,decision)
        self.steps = self.steps+1 if self.current==key else 1
        self.current = key
        self.age[key] = 0
