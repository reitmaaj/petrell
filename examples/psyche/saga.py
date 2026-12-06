"""A read-only editorial projection of committed deeds and selected thoughts.

A scene is not a new game state. Its facts are time-indexed evidence for prose.
No generated prose becomes input to the simulation or to a later scene.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass

from petrell import Atom
from petrell.presentation.frame import Frame, counted

UPKEEP = frozenset(("wait", "eat", "rest", "forage"))
PIVOTAL = frozenset(("claim", "raid", "duel", "venture"))
OUTWARD = UPKEEP | PIVOTAL | frozenset((
    "share", "insult", "apologize", "praise", "challenge", "comfort",
    "prepare", "arm", "protect",
))

THOUGHTS = {
    "forgive": "tries to relinquish anger toward {target}",
    "question": "questions their belief about {target}'s trustworthiness",
    "reflect": "reflects on guilt concerning {target}",
    "recall": "dwells on an injury associated with {target}",
    "brood": "nurses wrath toward {target}",
    "rationalize": "tries to justify their conduct toward {target} to themselves",
    "mourn": "works through grief associated with {target}",
    "reconsider": "reconsiders their feelings about {target}",
    "scheme": "resolves to take the crown from {target}",
    "resolve_revenge": "resolves to take vengeance on {target}",
    "resolve_help": "resolves to help {target}",
    "resolve_amends": "resolves to make amends to {target}",
    "resolve_confront": "resolves to confront {target}",
    "abandon_crown": "abandons the aim of taking the crown from {target}",
    "abandon_revenge": "abandons the aim of vengeance on {target}",
    "abandon_help": "abandons the aim of helping {target}",
    "abandon_amends": "abandons the aim of making amends to {target}",
    "abandon_confront": "abandons the aim of confronting {target}",
    "resolve_secure": "resolves to make {target} secure",
    "resolve_reign": "resolves to consolidate their reign through wealth and strength",
    "resolve_rebuild": "resolves to rebuild their own holding",
    "abandon_secure": "abandons the aim of securing {target}",
    "abandon_reign": "abandons the aim of consolidating their reign",
    "abandon_rebuild": "abandons the aim of rebuilding their holding",
}


def name(p):
    return "the hero" if p == "hero" else p.capitalize()


def deed_text(actor, action, target, result):
    """Translate outcomes into their established fictional meaning, not prose."""
    p, q = name(actor), name(target)
    if action in UPKEEP:
        return None
    if action == "claim":
        if result == "victory":
            return f"The crown passed from {q} to {p} after {p} prevailed in the contest."
        if result == "stale":
            return f"{p} sought the crown from {q}, but {q} no longer held it."
        return f"{p} failed to wrest the crown from {q}."
    if action == "raid":
        if result == "burned":
            return f"{p} raided {q}'s holding, destroying its irreplaceable heirloom."
        if result == "plundered":
            return f"{p} plundered wealth from {q}'s holding."
        if result == "empty":
            return f"{p} found nothing left to plunder in {q}'s holding."
        return f"{p}'s raid on {q} was repelled."
    if action == "duel":
        if result == "victory":
            return f"{p} defeated {q} in single combat."
        return f"{p} challenged {q} to single combat and lost."
    if action == "venture":
        if result == "victory":
            return f"{p} won wealth in a venture."
        return f"{p}'s venture failed."
    if result != "done":
        # Such failures reflect resource constraints, not a fictional refusal.
        if action == "share":
            return f"{p} tried to give provisions to {q}, but the transfer did not take place."
        if action == "protect":
            return f"{p} tried to lend strength to {q}, but the transfer did not take place."
        if action == "arm":
            return f"{p} tried to equip for conflict but could not gain arms."
        if action == "prepare":
            return f"{p} could gather no further strength."
        return f"{p}'s attempt at {action} concerning {q} failed."
    return {
        "share": f"{p} gave provisions to {q}.",
        "insult": f"{p} insulted {q}.",
        "apologize": f"{p} sought to make amends to {q}.",
        "praise": f"{p} praised {q}.",
        "challenge": f"{p} challenged {q} to a tiring contest.",
        "comfort": f"{p} offered consolation to {q}.",
        "prepare": f"{p} gathered strength.",
        "arm": f"{p} spent wealth on arms.",
        "protect": f"{p} gave some of their own strength to {q}.",
    }[action]


def motive_text(kind, motive):
    labels = {
        "retain_crown": "keeping the crown",
        "self_image": "preserving self-regard",
        "habituation": "aversion to repeating the same deed",
        "commitment": "a standing commitment",
        "obsolete": "an aim no longer attainable as conceived",
        "plan": "a step in a plan",
    }
    return labels.get(motive, motive.replace("_", " "))


def private_evidence(turn, trace):
    """Preserve each selected thought and its changes, not all menu options."""
    groups = defaultdict(list)
    feelings = defaultdict(list)
    intentions = defaultdict(list)
    for a in trace:
        if a.name == "feeling":
            feelings[a.args[0]].append(a.args[1:])
        elif a.name == "intention":
            intentions[a.args[0]].append(a.args[1:])
        elif a.name in ("decision", "reason", "plan_view", "mental_change", "purpose_view", "purpose_step"):
            groups[a.args[:2]].append(a)
    out = []
    for p in sorted(feelings.keys() | intentions.keys()):
        if feelings[p]:
            # Keep all significant feelings from the first decision of the turn,
            # in one record so request chunking cannot separate their ownership.
            out.append(Atom("felt", (turn, p, "; ".join(
                f"{e} concerning {name(target)} (strength {i} of 5)"
                for e, target, i in sorted(feelings[p], key=lambda x: (-x[2], x[:2]))))))
        if intentions[p]:
            out.append(Atom("intended", (turn, p, "; ".join(
                f"{g} concerning {name(target)} (commitment {i} of 5)"
                for g, target, i in sorted(intentions[p])))))
    for (p, index), records in sorted(groups.items()):
        selected, = (a for a in records if a.name == "decision")
        _, _, action, target = selected.args
        purpose = [a.args[2:] for a in records if a.name == "purpose_view"]
        if index == 1 and purpose:
            out.extend(Atom("purpose", (turn, p, goal, target, status))
                       for goal, target, status in purpose)
        if action in UPKEEP:
            continue
        if action in OUTWARD:
            verb = f"chose to attempt {action}" + (
                f" concerning {name(target)}" if p != target else "")
        else:
            verb = THOUGHTS.get(action, action.replace("_", " ") + " concerning {target}").format(
                target=name(target))
        support, oppose, changes, plans, steps = [], [], [], [], []
        for a in records:
            if a.name == "reason":
                _, _, kind, reason, intensity = a.args
                row = (intensity, motive_text(kind, reason))
                (support if kind == "support" else oppose).append(row)
            elif a.name == "mental_change":
                _, _, predicate, *subject, old, new = a.args
                changes.append(f"{predicate} {' '.join(map(str, subject))}: {old} to {new}")
            elif a.name == "purpose_step":
                _, _, goal, target, rank = a.args
                steps.append(f"{goal} concerning {name(target)}")
            elif a.name == "plan_view":
                _, _, goal, target, stage = a.args
                plans.append(f"{goal} concerning {name(target)}: {stage}")
        def ranked(rows):
            return ", ".join(label for _, label in sorted(rows, reverse=True)[:3])
        # Reasons are evidence of pressures present, not proof of subjective causation.
        parts = [verb]
        if support:
            parts.append("pressures in favor: " + ranked(support))
        if oppose:
            parts.append("pressures against: " + ranked(oppose))
        if changes:
            parts.append("actual inward changes: " + "; ".join(sorted(changes)))
        if steps:
            parts.append("this choice is a pursuit or review step for: " + "; ".join(sorted(set(steps))))
        if plans:
            parts.append("plans before the choice: " + "; ".join(sorted(plans)))
        out.append(Atom("choice_in_scene", (turn, p, index, " | ".join(parts))))
    return out


@dataclass(frozen=True)
class Episode:
    number: int
    deeds: tuple
    private: tuple


class Saga:
    """Bounded chronological scenes with a short, factual continuity window."""
    def __init__(self, size=5, minds=()):
        if not 1 <= size <= 10:
            raise ValueError("scene size must be from 1 to 10")
        self.size = size
        self.minds = frozenset(minds)
        self.pending = []
        self.history = ()
        self.number = 0

    def append(self, turn, actions, trace=()):
        # Enforce projection scope here as well as in the selector.
        private = tuple(a for a in trace if a.args and a.args[0] in self.minds)
        if self.pending and turn != self.pending[-1].number + 1:
            raise ValueError("nonconsecutive scene turns")
        self.pending.append(Episode(turn, tuple(actions), private))
        return len(self.pending) >= self.size

    def frame(self, epoch):
        if not self.pending:
            return None
        first, last = self.pending[0].number, self.pending[-1].number
        rows = [Atom("scene_span", (first, last))]
        rows.extend(Atom("earlier_deed", item) for item in self.history)
        new_history = []
        ordinary = Counter()
        for episode in self.pending:
            turn = episode.number
            for actor, action, target, result in episode.deeds:
                text = deed_text(actor, action, target, result)
                if text is None:
                    ordinary[action] += 1
                    continue
                rows.append(Atom("deed", (turn, actor, text)))
                if action in PIVOTAL:
                    new_history.append((turn, actor, text))
            rows.extend(private_evidence(turn, episode.private))
        # Upkeep consumes game time but isn't a scene of its own. Supply only
        # a coarse factual context, never raw success flags or individual meals.
        if ordinary:
            rows.append(Atom("ordinary_interval", (sum(ordinary.values()),
                ", ".join(sorted({"wait": "waiting", "rest": "rest",
                                  "eat": "meals", "forage": "gathering provisions"}[a]
                                 for a in ordinary)))))
        self.history = (self.history + tuple(new_history))[-4:]
        self.pending.clear()
        self.number += 1
        # No diff fields: an older last(...) tuple ceasing to be current is
        # not a deed or a loss, and should never appear in the story.
        return Frame("hall_minds" if self.minds else "hall", epoch, "saga",
                     state=counted(Counter(rows)))

    def display(self, session, epoch, write=print):
        frame = self.frame(epoch)
        if frame is not None:
            write(f"\nScene {self.number}")
            session.display(frame, write)
