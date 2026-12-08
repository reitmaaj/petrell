"""Summarize completed experiment runs and matched initial-state interventions."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median


def metrics(row):
    d, s = row["diagnostics"], row["simulation"]
    f = d["cumulative_flows"]
    def episodes(kind, status):
        return d["lifecycles"].get(kind, {}).get(status, {}).get("count", 0)
    return {
        "population_remaining_fraction": d["final_population"] / max(1, d["initial_population"]),
        "civilian_deaths": f.get("civilian_deaths", 0),
        "displaced_deaths": f.get("displaced_deaths", 0),
        "displaced_remaining": d.get("final_displaced", 0),
        "military_rations": f.get("military_consumed", 0),
        "resettled": f.get("resettled", 0),
        "demobilizations": s["commands"].get("demobilize", 0),
        "mobilizations": s["commands"].get("recruit", 0) + s["commands"].get("reconstitute_company", 0),
        "released_to_catchment": f.get("released_to_catchment", 0),
        "cargo_redirections": s["commands"].get("redirect_cargo", 0),
        "same_cargo_reversals": d.get("same_cargo_reversals"),
        "desertions": f.get("desertions", 0),
        "battle_losses": f.get("battle_losses", 0),
        "tax_coins": f.get("tax_paid", 0),
        "lots_sold": f.get("lots_sold", 0),
        "trade_profit": f.get("trade_profit", 0),
        "transaction_refusals": f.get("purchase_refused", 0) + f.get("sale_refused", 0),
        "commission_fulfilled": episodes("commission", "fulfilled"),
        "commission_failed": episodes("commission", "failed"),
        "recon_fulfilled": episodes("recon", "fulfilled"),
        "recon_unresolved": episodes("recon", "unresolved"),
        "market_goal_reversals": d["reversals"].get("market_goal", 0),
        "mandate_reversals": d["reversals"].get("mandate", 0),
        "occupations": s["outcomes"].get("occupied", 0),
        "cpu_ms_per_activation": 1000 * s["cpu_s"] / max(1, s["activations"]),
    }


def describe(rows):
    if not rows:
        return {}
    result = {}
    for k in sorted({k for row in rows for k in row}):
        values = [row[k] for row in rows if row.get(k) is not None]
        if values:
            result[k] = {"median": median(values), "min": min(values), "max": max(values), "n": len(values)}
    return result


def summarize(rows):
    groups, pairs = defaultdict(list), defaultdict(list)
    specifications, initial_states, final_states, trials = (defaultdict(set) for _ in range(4))
    by_key = {}
    incomplete = []
    revisions = {row["metadata"].get("provenance", {}).get("git_head") for row in rows}
    if len(revisions) > 1:
        raise ValueError("mixed Git revisions; report separately")
    for row in rows:
        c = row["metadata"]["case"]
        if not row["simulation"]["finished"]:
            incomplete.append(row["metadata"]["case_id"])
            continue
        key = (c["size"], c["days"], c["world_seed"], c["seed"], c["geography"] if "geography" in c else "legacy", c["variant"])
        if key in by_key:
            raise ValueError("duplicate size/horizon/seed/variant: " + repr(key))
        by_key[key] = row
        # Audit and journal settings materially affect CPU timing.
        group = (c["size"], c["days"], c.get("geography", "legacy"), c["variant"], row["metadata"]["phase"],
                 row["metadata"]["audit"], row["metadata"]["events"])
        groups[group].append(metrics(row))
        spec = row["metadata"]["specification_sha256"]
        specifications[group].add(spec)
        initial_states[group].add(row["metadata"]["initial_digest"])
        final_states[group].add(row["simulation"]["final_digest"])
        trials[group].add((spec, c["seed"]))
    unmatched = []
    for key, row in by_key.items():
        size, days, ws, seed, geography, variant = key
        if variant == "baseline":
            continue
        baseline_variant = row["metadata"]["case"].get("compare_to", "baseline")
        baseline = by_key.get((size, days, ws, seed, geography, baseline_variant))
        if baseline is None:
            unmatched.append(row["metadata"]["case_id"])
            continue
        bcase = baseline["metadata"]["case"]
        if any(bcase[k] for k in ("failed_harvests", "closed_roads", "initial_overrides")):
            raise ValueError("paired baseline is itself perturbed")
        x, y = metrics(row), metrics(baseline)
        delta = {k: x[k] - y[k] for k in x if x[k] is not None and y[k] is not None}
        # Never compare instrumented times across unlike modes.
        if any(row["metadata"][k] != baseline["metadata"][k] for k in ("audit", "events")):
            del delta["cpu_ms_per_activation"]
        pairs[(size, days, geography, variant, baseline_variant, row["metadata"]["phase"], baseline["metadata"]["phase"], row["metadata"]["audit"], row["metadata"]["events"],
               baseline["metadata"]["audit"], baseline["metadata"]["events"])].append(delta)
    return {
        "groups": [{"size": size, "days": days, "variant": variant, "geography": geography, "phase": phase,
                    "audit": audit, "events": events, "n": len(values),
                    "metrics": describe(values),
                    "distinct_specifications": len(specifications[(size, days, geography, variant, phase, audit, events)]),
                    "distinct_initial_states": len(initial_states[(size, days, geography, variant, phase, audit, events)]),
                    "distinct_final_states": len(final_states[(size, days, geography, variant, phase, audit, events)]),
                    "distinct_specification_seed_pairs": len(trials[(size, days, geography, variant, phase, audit, events)])}
                   for (size, days, geography, variant, phase, audit, events), values in sorted(groups.items())],
        "paired_deltas": [{"size": size, "days": days, "variant": variant, "geography": geography,
                          "phase": phase, "baseline_phase": bp, "baseline_variant": baseline_variant,
                          "audit": audit, "events": events,
                          "baseline_audit": ba, "baseline_events": be,
                          "n": len(values), "delta": describe(values)}
                         for (size, days, geography, variant, baseline_variant, phase, bp, audit, events, ba, be), values in sorted(pairs.items())],
        "incomplete_cases": incomplete, "unmatched_interventions": unmatched,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        paths = sorted(args.directory.glob("*/summary.json"))
        if not paths:
            raise ValueError("no run summaries")
        report = summarize([json.loads(p.read_text(encoding="utf-8")) for p in paths])
        output = json.dumps(report, indent=2, sort_keys=True) + "\n"
        if args.output:
            args.output.write_text(output, encoding="utf-8")
        else:
            print(output, end="")
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    main()
