"""Homeric scenario: authoritative transitions use Petrell's PMR evaluator.

A first vertical slice, not yet a full 24-book simulation.
"""
from collections import Counter
from .policy import Policy
from .agency import Resolver, world_options, label, authority
from .values import observe as observe_values
from .provenance import Provenance
from .threads import Threads
from .scheduling import Scheduler
from .participation import compile_participation
from .activity_view import observe as observe_activity
from petrell import Atom, parse
from petrell.evaluator import Evaluator

# Static social relationships and individual priorities, not plot milestones.
CAST = {
    "achilles": ("achaean", 9, "honour"),
    "agamemnon": ("achaean", 6, "authority"),
    "patroclus": ("achaean", 6, "loyalty"),
    "odysseus": ("achaean", 7, "coalition"),
    "menelaus": ("achaean", 7, "justice"),
    "diomedes": ("achaean", 8, "glory"),
    "ajax": ("achaean", 8, "duty"),
    "nestor": ("achaean", 2, "counsel"),
    "phoenix": ("achaean", 2, "loyalty"),
    "hector": ("trojan", 8, "duty"),
    "paris": ("trojan", 5, "survival"),
    "aeneas": ("trojan", 7, "duty"),
    "sarpedon": ("trojan", 7, "glory"),
    "glaucus": ("trojan", 6, "honour"),
    "dolon": ("trojan", 4, "glory"),
    "polydamas": ("trojan", 5, "prudence"),
    "priam": ("trojan", 1, "family"),
    "astyanax": ("trojan", 0, "family"),
    "andromache": ("trojan", 0, "family"),
    "helen": ("trojan", 0, "belonging"),
    "hecuba": ("trojan", 0, "family"),
    "chryses": ("neutral", 0, "family"),
    "briseis": ("neutral", 0, "freedom"),
    "chryseis": ("neutral", 0, "freedom"),
}
GODS = ("zeus", "hera", "athena", "apollo", "poseidon", "aphrodite",
        "ares", "thetis", "hermes", "hephaestus", "iris", "hypnos", "artemis", "scamander")

def fact(name, *args):
    import json
    return name + "(" + ",".join(json.dumps(a) for a in args) + ")."

def source():
    from pathlib import Path
    lines = [(Path(__file__).parent / name).read_text(encoding="utf-8")
             for name in ("world.pmr", "episodes.pmr", "divine_war.pmr", "encounters.pmr", "operations.pmr", "duels.pmr", "cognition.pmr")]
    for p, (side, prowess, value) in CAST.items():
        lines += [fact("person", p), fact("side", p, side),
                  fact("prowess", p, prowess), fact("value", p, value),
                  fact("life", p, "alive"), fact("available", p)]
        if prowess >= 5:
            lines += [fact("warrior", p), fact("service", p, "active")]
    for g in GODS:
        lines += [fact("god", g), fact("available", g)]
    for p in CAST:
        lines += [fact("withdrawal_available", p), fact("games_available", p)]
    for p,c in (("chryses","chryseis"), ("priam","hector"), ("hector","andromache"), ("andromache","hector"), ("hecuba","hector")):
        lines += [fact("lament_available",p,c)]
    for g in ("hera","athena","poseidon"):
        lines += [fact("divine_allegiance",g,"achaean"),fact("intervention_available",g)]
    lines += [fact("trickster","hera"),fact("bargain_available","hera"),fact("sleep_power","hypnos"),
              fact("kin","andromache","hector"),fact("kin","hecuba","hector")]
    for p in CAST:
        for q in CAST:
            if p != q:
                lines += [fact("distinct", p, q)]
    for a in range(13):
        for b in range(13):
            if a != b:
                lines += [fact("unequal_level", a, b)]
        for delta in (-2, -1, 1, 2):
            lines += [fact("arithmetic_shift", a, delta, max(0, min(12, a + delta)))]
    for p, (side, strength, _) in CAST.items():
        for q, (other, rival, _) in CAST.items():
            if side != other and side != "neutral" and other != "neutral" and strength >= 5 and rival >= 5:
                lines += [fact("opponent", p, q)]
                if strength >= rival:
                    lines += [fact("can_defeat", p, q)]
    for n in range(13):
        lines.append(fact("loss_table",n,max(0,n-1)))
        if n:
            lines.append(fact("decrement_table",n,n-1))
            lines.append(fact("positive_table",n))
    lines += ["decrement(N,M) :- decrement_table(N,M).",
              "loss_step(N,M) :- loss_table(N,M).",
              "positive(N) :- positive_table(N)."]
    for n in range(64):
        lines.append(fact("watch_successor",n,n+1))
    for a in ("plain","wall","ships"):
        for b in ("plain","wall","ships"):
            if a != b:
                lines.append(fact("different_front_fact",a,b))
    lines += ["next_watch(N,M) :- watch_successor(N,M).",
              "different_front(A,B) :- different_front_fact(A,B)."]
    lines.append("shift(N,D,M) :- arithmetic_shift(N,D,M).")
    return "\n".join(lines)

def load_game():
    doc = parse(compile_participation(source()))
    facts = Counter(doc.facts)
    # Instantiate declarative initial state schemas for every participant.
    kinds = [a.args[0] for a in doc.facts if a.name == "affect_kind"]
    agents = {a.args[0] for a in doc.facts if a.name in ("person","god")}
    for p in sorted(agents):
        facts[Atom("grief_status",(p,"unmourned"))] = 1
        for kind in kinds:
            facts[Atom("affect",(p,kind,0))] = 1
    return facts, Evaluator(doc.rules, doc.clauses)

def decision(transition):
    return next(a.args for a in transition.rhs if a.name == "event")

def run(seed=7, turns=150, human=None, *, trace=None, dramatic=None, appraisal=None, deliberation=None, activities=None, before_choice=None):
    state, evaluator = load_game()
    policy = Policy(seed)
    resolver = Resolver(seed)
    scheduler = Scheduler()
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
            activities.append(observe_activity(chosen,before,state,decision))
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
