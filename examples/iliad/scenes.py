"""Read-only scene construction from committed events.

This is a deterministic symbolic presentation, not an LLM narrator.
"""
from dataclasses import dataclass

DOMAINS = {
    "supplicate":"sacred", "refuse":"sacred", "punish":"sacred", "return":"sacred",
    "seize":"honour", "withdraw":"honour", "embassy":"honour", "reject":"honour",
    "accept":"honour", "petition":"divine", "appeal":"divine", "promise":"divine",
    "prohibit":"divine", "seek_aid":"divine", "grant_aid":"divine",
    "distract":"divine", "assist":"divine", "inspire":"divine", "rescue":"divine",
    "break_truce":"diplomacy", "offer_truce":"diplomacy", "accept_truce":"diplomacy",
    "reject_truce":"diplomacy", "challenge":"duel", "accept_duel":"duel",
    "cast_spear":"duel", "ward_spear":"duel", "close_distance":"duel",
    "strike_shield":"duel", "force_back":"duel", "recover_footing":"duel",
    "propose_cessation":"duel", "accept_cessation":"duel", "reject_cessation":"duel",
    "decline_duel":"duel", "prevail":"duel", "win_duel":"duel",
    "visit_family":"family", "plead":"family", "heed_family":"family",
    "resume_duty":"family", "exchange_gifts":"hospitality", "advise":"council",
    "heed_counsel":"council", "reject_counsel":"council",
    "learn_death":"grief", "mourn":"grief", "lament":"grief",
    "ransom":"rites", "release_body":"rites", "refuse_ransom":"rites",
    "recover_body":"rites", "bury":"rites", "funeral_games":"rites",
    "return_to_battle":"revenge", "avenge":"revenge",
}
QUESTIONS = {
    "sacred":"Will sacred obligations prevail over royal authority?",
    "honour":"Can honour and collective duty be reconciled?",
    "divine":"Whose purposes will prevail among the gods?",
    "diplomacy":"Can the opponents end their conflict?",
    "duel":"How will the challenge be resolved?",
    "family":"Will family or public duty prevail?",
    "hospitality":"Will inherited obligations overcome enmity?",
    "council":"Will the commander accept counsel?",
    "grief":"How will loss transform the survivors?",
    "rites":"Will the dead receive their due?",
    "revenge":"What will vengeance cost?",
    "war":"How will the fortunes of battle change?",
}

@dataclass(frozen=True)
class Scene:
    start: int
    end: int
    domain: str
    events: tuple
    callbacks: tuple

def scenes(history, limit=8):
    if limit < 1:
        raise ValueError("positive scene limit required")
    last = {}
    pending = []
    domain = None
    start = 0
    callbacks = set()
    for i, event in enumerate(history, 1):
        actor, verb, target = event
        kind = DOMAINS.get(verb, "war")
        if pending and (kind != domain or len(pending) >= limit):
            yield Scene(start, i-1, domain, tuple(pending), tuple(sorted(callbacks)))
            pending, callbacks = [], set()
        if not pending:
            start, domain = i, kind
        for person in (actor, target):
            previous = last.get(person)
            if previous is not None and previous < start:
                callbacks.add(previous)
            last[person] = i
        pending.append(event)
    if pending:
        yield Scene(start, len(history), domain, tuple(pending), tuple(sorted(callbacks)))

def render(history, write=print):
    write("In the tenth year of the war, the Achaeans lay before Troy.")
    for i, scene in enumerate(scenes(history), 1):
        write(f"\nScene {i}: {scene.domain} ({scene.start}–{scene.end})")
        write(QUESTIONS[scene.domain])
        if scene.callbacks:
            write("Earlier appearances: " + ", ".join(map(str, scene.callbacks)))
        for actor, verb, target in scene.events:
            write(f"  {actor}: {verb.replace('_', ' ')} {target}")


# A scene is a chronological interval. Threads span intervals; unrelated
# intervening events are retained, never silently reordered or discarded.
def dramatic_scenes(history, dramatic, trace, limit=8):
    if limit < 1:
        raise ValueError("positive scene limit required")
    if len(history) != len(dramatic) or len(history) != len(trace):
        raise ValueError("incomplete narrative observations")
    start = 1
    keys = set()
    for i, event in enumerate(history, 1):
        changes, active = dramatic[i-1]
        event_keys = {t.key for t in changes}
        parents = set(trace[i-1])
        linked = bool(keys & event_keys or any(start <= n < i for n in parents))
        previous_domain = DOMAINS.get(history[i-2][1], "war") if i > 1 else None
        domain = DOMAINS.get(event[1], "war")
        if i > start and (i-start >= limit or (not linked and domain != previous_domain)):
            yield build_scene(history, dramatic, trace, start, i-1)
            start, keys = i, set()
        keys.update(event_keys)
    if start <= len(history):
        yield build_scene(history, dramatic, trace, start, len(history))

def build_scene(history, dramatic, trace, start, end):
    events = tuple(history[start-1:end])
    changes = [t for i in range(start,end+1) for t in dramatic[i-1][0]]
    domain = DOMAINS.get(events[0][1], "war")
    callbacks = {n for i in range(start,end+1) for n in trace[i-1] if 0 < n < start}
    callbacks.update(t.opened for t in changes if 0 < t.opened < start)
    return Scene(start,end,domain,events,tuple(sorted(callbacks)))

def scene_threads(scene, dramatic):
    changes = tuple((i,t) for i in range(scene.start,scene.end+1)
                    for t in dramatic[i-1][0])
    active = dramatic[scene.end-1][1]
    return changes, active


def activity_scenes(history, dramatic, trace, activities, limit=12):
    """Preserve chronology and never merge distinct located activities.

    Explicit start/end boundaries dominate resource-level causal linkage.
    A resumed interval receives its earlier activity as context, not as
    another occurrence of the earlier events.
    """
    if not len(history)==len(dramatic)==len(trace)==len(activities):
        raise ValueError("incomplete activity observations")
    if limit < 1:
        raise ValueError("positive scene limit required")
    start = 1
    last = {}
    def make(lo,hi):
        base = build_scene(history,dramatic,trace,lo,hi)
        first = activities[lo-1]
        callbacks = set(base.callbacks)
        if first.key in last and last[first.key] < lo:
            callbacks.add(last[first.key])
        last[first.key] = hi
        return Scene(lo,hi,first.domain,base.events,tuple(sorted(callbacks)))
    for i in range(2,len(history)+1):
        previous,current = activities[i-2:i]
        same = previous.key == current.key
        # A semantic phase boundary wins over an arbitrary size limit.
        # Long active meetings can exceed the normal scene size.
        if (not same or previous.phase=="end" or current.phase=="start"
                or (i-start>=limit and current.key[0]=="initiative")):
            yield make(start,i-1)
            start = i
    if history:
        yield make(start,len(history))
