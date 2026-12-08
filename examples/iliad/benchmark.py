"""Independent reference-arc assessment. Never imported by the policy."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Milestone:
    name: str
    event: tuple
    requires: tuple = ()

REFERENCE = (
    Milestone("supplication", ("chryses","supplicate","agamemnon")),
    Milestone("refusal", ("agamemnon","refuse","chryses"), ("supplication",)),
    Milestone("plague", ("apollo","punish","agamemnon"), ("refusal",)),
    Milestone("restitution", ("agamemnon","return","chryses"), ("plague",)),
    Milestone("humiliation", ("agamemnon","seize","achilles"), ("restitution",)),
    Milestone("withdrawal", ("achilles","withdraw","agamemnon"), ("humiliation",)),
    Milestone("petition", ("achilles","petition","thetis"), ("withdrawal",)),
    Milestone("divine_promise", ("zeus","promise","thetis"), ("petition",)),
    Milestone("embassy", ("odysseus","embassy","achilles"), ("withdrawal",)),
    Milestone("refused_embassy", ("achilles","reject","odysseus"), ("embassy",)),
    Milestone("delegation", ("achilles","delegate","patroclus"), ("withdrawal",)),
    Milestone("loss", ("hector","slay","patroclus"), ("delegation",)),
    Milestone("grief", ("achilles","mourn","patroclus"), ("loss",)),
    Milestone("return", ("achilles","return_to_battle","hector"), ("grief",)),
    Milestone("revenge", ("achilles","avenge","hector"), ("return",)),
    Milestone("patroclus_burial", ("achilles","bury","patroclus"), ("loss",)),
    Milestone("games", ("achilles","funeral_games","patroclus"), ("patroclus_burial",)),
    Milestone("ransom", ("priam","ransom","achilles"), ("revenge",)),
    Milestone("mercy", ("achilles","release_body","priam"), ("ransom",)),
    Milestone("hector_burial", ("priam","bury","hector"), ("mercy",)),
)

def assess(history):
    """Report occurrence and temporal precedence separately; not causation."""
    matched = {}
    for i, event in enumerate(history):
        for m in REFERENCE:
            if m.name not in matched and event == m.event and all(r in matched and matched[r] < i for r in m.requires):
                matched[m.name] = i
    seen = {tuple(e) for e in history}
    return {
        "ordered": len(matched),
        "present": sum(m.event in seen for m in REFERENCE),
        "total": len(REFERENCE),
        "matched": matched,
        "missing": [m.name for m in REFERENCE if m.name not in matched],
    }

def main():
    import argparse
    from .scenario import run
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seeds", type=int, default=20)
    p.add_argument("--turns", type=int, default=150)
    a = p.parse_args()
    if a.seeds < 1 or a.turns < 1:
        p.error("positive seeds and turns required")
    scores = []
    for seed in range(a.seeds):
        _, history = run(seed, a.turns)
        report = assess(history)
        scores.append(report["ordered"])
        print(seed, report)
    print("Mean ordered coverage:", sum(scores)/len(scores), "/", len(REFERENCE))
if __name__ == "__main__":
    main()
