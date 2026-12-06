import argparse
from pathlib import Path
from collections import Counter
from petrell import Atom
from petrell.presentation.frame import make_frame
from petrell.presentation.session import add_arguments, configured_session
from .scenario import CAST, GODS, run
from .scenes import dramatic_scenes, scene_threads, QUESTIONS
from .closure import coherence, assess

def main():
    p = argparse.ArgumentParser(description="Homeric PMR scenario, experimental")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--turns", type=int, default=150)
    p.add_argument("--human", choices=(*CAST, *GODS, "none"), default="none")
    p.add_argument("--diagnostics", action="store_true")
    p.add_argument("--ending", choices=("budget","closure"), default="closure",
                   help="present through first qualifying dramatic closure or full simulation budget")
    add_arguments(p)
    a = p.parse_args()
    if a.turns < 0:
        p.error("negative turn count")
    if a.spectator:
        p.error("Iliad presentation uses committed public events only")
    with configured_session(a, p, Path(__file__).parent) as session:
        trace = []
        dramatic = []
        appraisal = []
        deliberation = []
        state, history = run(a.seed, a.turns, None if a.human == "none" else a.human, trace=trace, dramatic=dramatic, appraisal=appraisal, deliberation=deliberation)
        reports = list(assess(dramatic))
        candidates = [r.event for r in reports if r.candidate]
        end = candidates[0] if a.ending == "closure" and candidates else len(history)
        presented = history[:end]
        report = reports[end-1] if end else None
        print("In the tenth year of the war, the Achaeans lay before Troy.")
        for i, scene in enumerate(dramatic_scenes(presented, dramatic[:end], trace[:end]), 1):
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
            changes, active = scene_threads(scene, dramatic)
            for j,t in changes:
                facts[Atom("thread_change", (j,t.status,t.opened,*t.key))] = 1
                facts[Atom("thread_question", (t.opened,*t.key,t.question))] = 1
            for t in active:
                facts[Atom("open_thread", (t.opened,t.updated,*t.key))] = 1
            for j in range(scene.start, scene.end+1):
                for change in appraisal[j-1]:
                    facts[Atom("value_change", (j,change.actor,change.value,change.before,change.after,change.reason))] = 1
            for j in range(scene.start, scene.end+1):
                tradeoffs, revision = deliberation[j-1]
                for t in tradeoffs:
                    facts[Atom("commitment_evaluation", (j,t.purpose,t.target,t.strength,round(100*t.gain)))] = 1
                if revision:
                    actor, old, new = revision
                    facts[Atom("strategy_revision", (j,actor,old.approach if old else "none",new.approach if new else "none"))] = 1
            if scene.end == end and report and report.candidate:
                facts[Atom("narrative_closure", (end,round(100*report.coverage)))] = 1
            if session is None:
                for j,event in enumerate(scene.events, scene.start):
                    print(j, *event)
                for j,t in changes:
                    print(f"  {t.status}: {t.key} (since {t.opened})")
            else:
                session.display(make_frame("epic", i, "scene", facts), print)
        print("Narrative ending:", "dramatic closure" if report and report.candidate else "simulation limit or quiescence", f"({end}/{len(history)} events presented)")
        if a.diagnostics:
            print("Narrative diagnostics:", coherence(history, dramatic, trace))
        print("Buried at simulation end:", ", ".join(sorted(x.args[0] for x in state if x.name == "buried")) or "none")
if __name__ == "__main__":
    main()
