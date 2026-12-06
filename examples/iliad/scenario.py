"""Homeric scenario: authoritative transitions use Petrell's PMR evaluator.

A first vertical slice, not yet a full 24-book simulation.
"""
from collections import Counter
from random import Random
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
    "polydamas": ("trojan", 5, "prudence"),
    "priam": ("trojan", 1, "family"),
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
    lines = [(Path(__file__).parent / "world.pmr").read_text()]
    for p, (side, prowess, value) in CAST.items():
        lines += [fact("person", p), fact("side", p, side),
                  fact("prowess", p, prowess), fact("value", p, value),
                  fact("life", p, "alive")]
        if prowess >= 5:
            lines += [fact("warrior", p), fact("service", p, "active")]
    for g in GODS:
        lines += [fact("god", g)]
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
        for delta in (-2, -1, 1, 2):
            lines += [fact("shift", a, delta, max(0, min(12, a + delta)))]
    for p, (side, strength, _) in CAST.items():
        for q, (other, rival, _) in CAST.items():
            if side != other and side != "neutral" and other != "neutral" and strength >= 5 and rival >= 5:
                lines += [fact("opponent", p, q)]
                if strength >= rival:
                    lines += [fact("can_defeat", p, q)]
    return "\n".join(lines)

def load_game():
    doc = parse(source())
    return Counter(doc.facts), Evaluator(doc.rules, doc.clauses)

def decision(transition):
    return next(a.args for a in transition.rhs if a.name == "event")

def run(seed=7, turns=150, human=None):
    state, evaluator = load_game()
    rng = Random(seed)
    history = []
    for _ in range(turns):
        snapshot = evaluator.evaluate(state)
        options = snapshot.options()
        if not options:
            break
        weights = {}
        for a in snapshot.derived:
            if a.name == "priority":
                key = a.args[:3]
                weights[key] = max(weights.get(key, 0), a.args[3])
        def rank(t):
            return weights.get(decision(t), 1)
        if human:
            choices = [t for t in options if decision(t)[0] == human]
        else:
            choices = []
        if choices:
            print("\n".join(f"{i+1}. {decision(t)}" for i,t in enumerate(choices)))
            answer = input("Choice (empty delegates): ").strip()
            chosen = choices[int(answer)-1] if answer.isdigit() and 1 <= int(answer) <= len(choices) else None
        else:
            chosen = None
        if chosen is None:
            # Positive priorities express local urgency, not chapter order.
            chosen = rng.choices(options, weights=[rank(t)**3 for t in options])[0]
        state = snapshot.apply((chosen,))
        history.append(decision(chosen))
        # Events are transient output; the authoritative state retains their effects.
        # Remove via a PMR cleanup transition below, not direct mutation.
        clean = evaluator.evaluate(state)
        cleanup = [t for t in clean.options() if any(a.name == "event" for a in t.lhs)]
        if len(cleanup) != 1:
            raise RuntimeError("expected one event acknowledgement")
        state = clean.apply(cleanup)
        if state[Atom("buried", ("hector",))] and state[Atom("buried", ("patroclus",))]:
            break
    return state, history
