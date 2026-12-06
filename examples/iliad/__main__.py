import argparse
from pathlib import Path
from collections import Counter
from petrell import Atom
from petrell.presentation.frame import make_frame
from petrell.presentation.session import add_arguments, configured_session
from .scenario import CAST, GODS, run
from .scenes import scenes, render, QUESTIONS

def main():
    p = argparse.ArgumentParser(description="Homeric PMR scenario, experimental")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--turns", type=int, default=150)
    p.add_argument("--human", choices=(*CAST, *GODS, "none"), default="none")
    add_arguments(p)
    a = p.parse_args()
    if a.turns < 0:
        p.error("negative turn count")
    if a.spectator:
        p.error("Iliad presentation uses committed public events only")
    with configured_session(a, p, Path(__file__).parent) as session:
        trace = []
        state, history = run(a.seed, a.turns, None if a.human == "none" else a.human, trace=trace)
        if session is None:
            render(history)
        else:
            for i, scene in enumerate(scenes(history), 1):
                print(f"\nScene {i}: {scene.domain}")
                facts = Counter(Atom("event", (j, *event))
                                for j, event in enumerate(scene.events, scene.start))
                facts[Atom("dramatic_question", (QUESTIONS[scene.domain],))] = 1
                causes = {parent for j in range(scene.start, scene.end+1)
                          for parent in trace[j-1] if parent < scene.start}
                for j in sorted(causes | set(scene.callbacks)):
                    facts[Atom("earlier_event", (j, *history[j-1]))] = 1
                for j in range(scene.start, scene.end+1):
                    for parent in trace[j-1]:
                        facts[Atom("resource_dependency", (j, parent))] = 1
                session.display(make_frame("epic", i, "scene", facts), print)
        print("Buried:", ", ".join(sorted(x.args[0] for x in state if x.name == "buried")) or "none")
if __name__ == "__main__":
    main()
