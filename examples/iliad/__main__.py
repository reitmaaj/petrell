import argparse
from pathlib import Path
from collections import Counter
from petrell import Atom
from petrell.presentation.frame import make_frame
from petrell.presentation.session import add_arguments, configured_session
from .scenario import CAST, GODS, run
from .scenes import activity_scenes, scene_threads
from .activity_view import TACTICAL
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
        activities = []
        state, history = run(a.seed, a.turns, None if a.human == "none" else a.human, trace=trace, dramatic=dramatic, appraisal=appraisal, deliberation=deliberation, activities=activities)
        reports = list(assess(dramatic))
        candidates = [r.event for r in reports if r.candidate]
        end = candidates[0] if a.ending == "closure" and candidates else len(history)
        presented = history[:end]
        report = reports[end-1] if end else None
        print("In the tenth year of the war, the Achaeans lay before Troy.")
        for i, scene in enumerate(activity_scenes(presented, dramatic[:end], trace[:end], activities[:end]), 1):
            print(f"\nScene {i}: {scene.domain}")
            facts = Counter()
            first, last = activities[scene.start-1], activities[scene.end-1]
            if first.location:
                facts[Atom("setting", (first.location,))] = 1
            tactical = Counter()
            for j,event in enumerate(scene.events, scene.start):
                actor,verb,target = event
                if verb in TACTICAL:
                    tactical[event] += 1
                else:
                    facts[Atom("event", (j,*event))] = 1
                for subject in activities[j-1].subjects:
                    facts[Atom("event_subject", (j,*subject))] = 1
                for change in appraisal[j-1]:
                    direction = "increased" if change.after > change.before else "decreased"
                    facts[Atom("motivation_change", (j,change.actor,change.value,direction,change.reason))] = 1
            for event,count in tactical.items():
                facts[Atom("tactical_summary", (*event,count))] = 1
            if first.key[0] == "operation":
                for record in first.before:
                    if record not in last.after:
                        facts[Atom("military_before", record)] = 1
                for record in last.after:
                    if record not in first.before:
                        facts[Atom("military_after", record)] = 1
            for j in scene.callbacks:
                if history[j-1][1] not in TACTICAL:
                    facts[Atom("earlier_event", (j,*history[j-1]))] = 1
            changes, active = scene_threads(scene, dramatic)
            if scene.end == end and report and report.candidate:
                facts[Atom("narrative_closure", (end,))] = 1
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
