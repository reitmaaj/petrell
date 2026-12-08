"""Compare matched Interregnum experiment directories across engine revisions.

Use event journals for transition-by-transition equality; summary-only
comparisons cannot establish identical intermediate trajectories.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path


METADATA = ("format", "case", "case_id", "specification_sha256",
            "initial_digest", "events", "audit", "rounds")
SEMANTICS = ("seed", "activations", "finished", "menus", "admitted",
             "commands", "outcomes", "final_digest")


def file_digest(path):
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load(directory):
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("not an experiment directory: " + str(directory))
    rows = {}
    for case in sorted(directory.iterdir()):
        if not case.is_dir() or case.name.startswith("."):
            continue
        path = case / "summary.json"
        if not path.is_file():
            raise ValueError("missing summary: " + str(case))
        row = json.loads(path.read_text(encoding="utf-8"))
        if row["metadata"]["case_id"] != case.name:
            raise ValueError("case identity mismatch: " + str(case))
        rows[case.name] = (case, row)
    if not rows:
        raise ValueError("empty experiment directory: " + str(directory))
    return rows


def compare(baseline, candidate, *, require_events=True):
    left, right = load(baseline), load(candidate)
    failures = []
    measurements = []
    if left.keys() != right.keys():
        failures.append({"case_sets": {"baseline_only": sorted(left.keys() - right.keys()),
                                       "candidate_only": sorted(right.keys() - left.keys())}})
    for key in sorted(left.keys() & right.keys()):
        old_dir, old = left[key]
        new_dir, new = right[key]
        a, b = old["metadata"], new["metadata"]
        x, y = old["simulation"], new["simulation"]
        mismatches = []
        for field in METADATA:
            if a[field] != b[field]:
                mismatches.append("metadata." + field)
        for field in SEMANTICS:
            if x[field] != y[field]:
                mismatches.append("simulation." + field)
        if not x["finished"] or not y["finished"]:
            mismatches.append("unfinished run")
        if a["audit"] and old["audited_activations"] != x["activations"]:
            mismatches.append("incomplete baseline audit")
        if b["audit"] and new["audited_activations"] != y["activations"]:
            mismatches.append("incomplete candidate audit")
        journal_checked = False
        if a["events"] and b["events"]:
            journal_checked = True
            if file_digest(old_dir / "events.jsonl") != file_digest(new_dir / "events.jsonl"):
                mismatches.append("event journal")
        elif require_events:
            mismatches.append("event journals required")
        if mismatches:
            failures.append({"case_id": key, "mismatches": mismatches})
        measurements.append({
            "case_id": key, "journal_checked": journal_checked,
            "baseline_cpu_s": x["cpu_s"], "candidate_cpu_s": y["cpu_s"],
            "cpu_ratio": y["cpu_s"] / x["cpu_s"] if x["cpu_s"] else None,
            "baseline_provenance": a.get("provenance"),
            "candidate_provenance": b.get("provenance"),
        })
    return {"passed": not failures, "require_events": require_events,
            "failures": failures, "matched_cases": measurements}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--summary-only", action="store_true",
                        help="allow missing journals; weaker semantic check")
    args = parser.parse_args(argv)
    try:
        report = compare(args.baseline, args.candidate,
                         require_events=not args.summary_only)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, "comparison error: " + str(exc) + "\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
