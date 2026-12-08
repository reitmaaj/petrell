"""Read-only chronological observations of committed activities."""
from dataclasses import dataclass
from .scheduling import activity
from .scenes import DOMAINS

START = frozenset(("supplicate","embassy","ransom","visit_family","challenge",
    "request_command","begin_assault","begin_counterattack","resume_operation","charge"))
END = frozenset(("refuse","reject","accept","return","resume_duty","heed_family",
    "release_body","refuse_ransom","decline_duel","win_duel","rescue","delegate",
    "breach","counterattack","end_operation","suspend_operation","abort_command",
    "interrupt_duel","retreat","slay","save_favourite","accept_cessation"))
TACTICAL = frozenset(("press_assault","press_counterattack","suffer_losses","damage_wall"))

@dataclass(frozen=True)
class ActivityEvent:
    key: tuple
    domain: str
    phase: str
    location: str
    before: tuple
    after: tuple
    subjects: tuple

def military_state(state):
    return tuple(sorted((a.name,*a.args) for a,n in state.items()
        if n>0 and a.name in ("strength","stores","fortification","front","watch")))

def observe(transition, before, after, decision, spec=None):
    if spec is None:
        from .scheduling import ActivitySpec
        spec = ActivitySpec.from_state(before)
    key = activity(transition,decision,spec)
    actor,verb,target = decision(transition)
    domain = DOMAINS.get(verb,"war")
    location = ""
    for a in (*transition.lhs,*transition.rhs):
        if a.name == "encounter":
            domain = {"supplication":"sacred","embassy":"honour",
                      "ransom":"rites","family":"family"}.get(a.args[2],domain)
            location = a.args[3]
            break
        if a.name == "exchanged":
            domain = {"supplication":"sacred","embassy":"honour",
                      "ransom":"rites","family":"family"}.get(a.args[2],domain)
        if a.name == "operation":
            location = a.args[2]
        if a.name in ("noticed_fear","comfort_ready"):
            domain,location = "family","courtyard"
        if a.name in ("challenge","duel","duel_danger"):
            domain,location = "duel","plain"
    phase = "start" if verb in START else "end" if verb in END else "step"
    subjects = tuple(sorted((a.name,*a.args) for a in set(transition.lhs)^set(transition.rhs)
                            if a.name in ("ownership","corpse","returned_body","buried","killed")))
    return ActivityEvent(key,domain,phase,location,military_state(before),
                         military_state(after),subjects)
