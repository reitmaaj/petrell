"""Homeric scenario: authoritative transitions use Petrell's PMR evaluator.

A first vertical slice, not yet a full 24-book simulation.
"""
from collections import Counter
from .policy import Policy
from .agency import Resolver, world_options, label, authority
from .values import observe as observe_values
from .provenance import Provenance
from .threads import Threads
from .scheduling import Scheduler, ActivitySpec
from .activity_view import observe as observe_activity
from petrell import Atom, parse
from petrell.evaluator import Evaluator

from pathlib import Path

_ROOT = Path(__file__).parent
_FILES = ("world.pmr", "episodes.pmr", "divine_war.pmr", "encounters.pmr",
          "operations.pmr", "duels.pmr", "cognition.pmr", "roster.pmr",
          "tables.pmr", "activities.pmr")

# Compatibility for the CLI and benchmark. The roster is the source of truth.
_roster = parse((_ROOT / "roster.pmr").read_text(encoding="utf-8")).facts
def _unary(name):
    return tuple(a.args[0] for a in _roster if a.name == name)
def _binary(name):
    return {a.args[0]:a.args[1] for a in _roster if a.name == name}
_sides, _prowess, _values = map(_binary, ("side","prowess","value"))
CAST = {p:(_sides[p],_prowess[p],_values[p]) for p in _unary("person")}
GODS = _unary("god")

def source():
    return "\n".join((_ROOT / name).read_text(encoding="utf-8") for name in _FILES)

def load_game():
    doc = parse(source())
    return Counter(doc.facts), Evaluator(doc.rules, doc.clauses)

def decision(transition):
    return next(a.args for a in transition.rhs if a.name == "event")

def run(seed=7, turns=150, human=None, *, trace=None, dramatic=None, appraisal=None, deliberation=None, activities=None, before_choice=None):
    state, evaluator = load_game()
    policy = Policy(seed)
    resolver = Resolver(seed)
    spec = ActivitySpec.from_state(state)
    scheduler = Scheduler(spec)
    history = []
    authorities = {a.args[0]:a.args[1] for a in state if a.name == "event_authority"}
    provenance = Provenance(state) if trace is not None else None
    threads = Threads(state) if dramatic is not None else None
    for _ in range(turns):
        snapshot = evaluator.evaluate(state)
        options = snapshot.options()
        options = scheduler.options(options, decision)
        if not options:
            break
        automatic = world_options(options, decision, authorities)
        reactions = [t for t in options if authority(decision(t), authorities) == "reaction"]
        chosen = None
        if automatic:
            if reactions and human and any(decision(t)[0] == human for t in reactions):
                choices = [t for t in reactions if decision(t)[0] == human]
                if before_choice:
                    before_choice(history, choices)
                print("\n".join(f"{i+1}. {label(decision(t))}" for i,t in enumerate(choices)))
                while True:
                    answer = input("Intervene? (empty declines): ").strip()
                    if not answer:
                        chosen = resolver.choose(automatic, decision)
                        break
                    if answer.isdigit() and 1 <= int(answer) <= len(choices):
                        chosen = choices[int(answer)-1]
                        break
                    print("Invalid choice.")
            else:
                chosen = resolver.choose((*automatic,*reactions), decision)
        elif human:
            choices = [t for t in options if decision(t)[0] == human]
            if choices:
                if before_choice:
                    before_choice(history, choices)
                print("\n".join(f"{i+1}. {label(decision(t))}" for i,t in enumerate(choices)))
                while True:
                    answer = input("Choice (empty delegates): ").strip()
                    if not answer:
                        break
                    if answer.isdigit() and 1 <= int(answer) <= len(choices):
                        chosen = choices[int(answer)-1]
                        break
                    print("Invalid choice.")
        policy.last_tradeoffs = ()
        policy.last_strategy_change = None
        if chosen is None:
            # Positive priorities express local urgency, not chapter order.
            chosen = policy.choose(state, snapshot, evaluator, decision, options=options)
        before = state
        state = snapshot.apply((chosen,))
        history.append(decision(chosen))
        scheduler.commit(chosen, decision)
        if activities is not None:
            activities.append(observe_activity(chosen,before,state,decision,spec))
        if deliberation is not None:
            deliberation.append((policy.last_tradeoffs, policy.last_strategy_change))
        value_changes = observe_values(before, state, history[-1])
        if appraisal is not None:
            appraisal.append(value_changes)
        if threads is not None:
            changes = threads.advance(len(history), before, state, chosen)
            dramatic.append((changes, tuple(sorted(threads.active.values(), key=lambda t: t.key))))
        if provenance is not None:
            provenance.record(2 * len(history)-1, chosen, history[-1])
        # Events are transient output; the authoritative state retains their effects.
        # Remove via a PMR cleanup transition below, not direct mutation.
        clean = evaluator.evaluate(state)
        cleanup = [t for t in clean.options() if any(a.name == "event" for a in t.lhs)]
        if len(cleanup) != 1:
            raise RuntimeError("expected one event acknowledgement")
        state = clean.apply(cleanup)
        if provenance is not None:
            provenance.record(2 * len(history), cleanup[0])
            trace.append(tuple((n+1)//2 for n in provenance.parents[2*len(history)-1]
                               if n % 2 and n < 2*len(history)-1))
        
    return state, history
