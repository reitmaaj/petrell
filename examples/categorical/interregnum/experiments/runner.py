"""Run reproducible, trusted Interregnum experiments outside the game engine."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import product
import json
from multiprocessing import get_context
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter, process_time

from petrell.categorical import Game
from petrell.categorical.simulation import digest, simulate

from ..generate import configuration, specification
from .accounting import PoliticalAccounting, World, set_field
from .diagnostics import Diagnostics
from .lifecycles import Lifecycles
from .telemetry import Telemetry

ROOT = Path(__file__).resolve().parent
SIZES = ("miniature", "standard", "large", "stress")
FORMAT = 1


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
                    encoding="utf-8")


def journal_line(stream, obj):
    stream.write(canonical(obj) + "\n")


def revision():
    try:
        root = ROOT
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root,
                                       text=True, stderr=subprocess.DEVNULL).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"],
                                              cwd=root, text=True))
        return {"git_head": head, "git_dirty": dirty}
    except (OSError, subprocess.SubprocessError):
        return {"git_head": None, "git_dirty": None}


class Journal(World):
    """Exact decoded changes, including private and hidden fields.

    Use the saved world specification and these records to reconstruct
    committed states. Never feed this journal to an in-game presenter.
    """
    def record(self, event):
        changes = []
        for i, f in enumerate(self.spec.fields):
            old, new = event.before.values[i], event.after.values[i]
            if old is new or old == new:
                continue
            for index, (x, y) in enumerate(zip(old, new)):
                if x == y:
                    continue
                args = []
                k = index
                for t in reversed(f.args):
                    k, v = divmod(k, self.spec.size(t))
                    args.append(self.spec.decode(t, v))
                changes.append([f.name, list(reversed(args)),
                                self.spec.decode(f.returns, x),
                                self.spec.decode(f.returns, y)])
        return dict(revision=event.after.revision,
                    day=int(self.get(event.before, "day")),
                    actor=event.command.actor, command=event.command.name,
                    arguments=dict(event.command.arguments), outcome=event.outcome,
                    revealed=event.revealed, audience=list(event.audience),
                    changes=changes)


def validate_case(case):
    keys = {"size", "days", "world_seed", "seed", "variant",
            "failed_harvests", "closed_roads", "initial_overrides"}
    if not keys <= set(case) or set(case) - keys - {"phase", "geography", "compare_to"}:
        raise ValueError("invalid experiment case keys")
    if type(case.get("phase", 5)) is not int or case.get("phase", 5) not in (5, 6):
        raise ValueError("experiment phase must be 5 or 6")
    if "compare_to" in case and (not isinstance(case["compare_to"], str) or
                                 not case["compare_to"] or case["compare_to"] == case["variant"]):
        raise ValueError("invalid comparison target")
    if case.get("geography", "legacy") not in ("legacy", "shuffled"):
        raise ValueError("invalid geography")
    if case["size"] not in SIZES or type(case["days"]) is not int or not 1 <= case["days"] <= 360:
        raise ValueError("invalid size or horizon (current world maximum 360 days)")
    if any(type(case[k]) is not int for k in ("world_seed", "seed")):
        raise ValueError("seeds must be integers")
    if not isinstance(case["variant"], str) or not case["variant"]:
        raise ValueError("invalid variant")
    for k in ("failed_harvests", "closed_roads"):
        if type(case[k]) is not list or any(type(v) is not str for v in case[k]):
            raise ValueError("invalid " + k)
    if type(case["initial_overrides"]) is not list:
        raise ValueError("initial_overrides must be an array")
    for patch in case["initial_overrides"]:
        if (type(patch) is not dict or set(patch) != {"field", "args", "value"} or
                type(patch["field"]) is not str or type(patch["args"]) is not list):
            raise ValueError("invalid initial override")
    return case


def case_id(case):
    # Variant names are metadata, not path fragments.
    return case["size"] + "-" + str(case["days"]) + "-" + sha256(
        canonical(case).encode("ascii")).hexdigest()[:16]


def expand_suite(raw):
    """Cartesian product of independently specified world and engine seeds."""
    if set(raw) != {"groups"} or type(raw["groups"]) is not list:
        raise ValueError("suite must contain groups")
    cases = []
    for group in raw["groups"]:
        allowed = {"sizes", "days", "world_seeds", "seeds", "variants"}
        if set(group) != allowed:
            raise ValueError("invalid suite group")
        for key in allowed:
            if type(group[key]) is not list or not group[key]:
                raise ValueError("empty or invalid suite axis: " + key)
        for size, days, world_seed, seed, variant in product(
                group["sizes"], group["days"], group["world_seeds"],
                group["seeds"], group["variants"]):
            if type(variant) is not dict or set(variant) - {
                    "name", "failed_harvests", "closed_roads", "initial_overrides", "phase", "geography", "compare_to"} or "name" not in variant:
                raise ValueError("invalid intervention variant")
            cases.append(validate_case(dict(
                size=size, days=days, world_seed=world_seed, seed=seed,
                variant=variant["name"], failed_harvests=variant.get("failed_harvests", []),
                closed_roads=variant.get("closed_roads", []),
                initial_overrides=variant.get("initial_overrides", []),
                **{k: variant[k] for k in ("phase", "geography", "compare_to") if k in variant})))
    if not cases or len({case_id(c) for c in cases}) != len(cases):
        raise ValueError("empty suite or duplicate cases")
    return cases


def build_world(case):
    config = configuration(case["size"], days=case["days"], seed=case["world_seed"],
                           failed_harvests=case["failed_harvests"],
                           closed_roads=case["closed_roads"], geography=case.get("geography", "legacy"))
    raw = specification(config, modular=False, phase=case.get("phase", 5))
    seen = set()
    for patch in case["initial_overrides"]:
        field, args, value = patch["field"], patch["args"], patch["value"]
        declaration = raw["fields"].get(field)
        if (declaration is None or not declaration.get("mutable", True) or
                len(args) != len(declaration["args"])):
            raise ValueError("invalid initial override: " + field)
        key = (field, tuple(args))
        if key in seen:
            raise ValueError("duplicate initial override")
        seen.add(key)
        set_field(raw, field, args, value)
    if case.get("phase", 5) == 6:
        total = sum(int(v) for f in ("population", "strength", "displaced")
                    for v in raw["fields"][f]["initial"])
        if total > len(raw["types"]["Displaced"])-1:
            raise ValueError("initial population exceeds displaced domain bound")
    return raw


def run_case(case, output, *, audit=True, events=True, rounds=1000000, provenance=None):
    """One run in a private staging directory, published only on success.

    A budget-exhausted run is still published but marked unfinished.
    A failed audit or exception leaves no misleading completed result.
    """
    validate_case(case)
    if audit and not __debug__:
        raise RuntimeError("accounting assertions require Python without -O")
    if type(rounds) is not int or rounds < 0:
        raise ValueError("invalid activation budget")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    name = case_id(case)
    final = output / name
    if final.exists():
        raise FileExistsError(final)
    stage = Path(tempfile.mkdtemp(prefix="." + name + "-", dir=output))
    try:
        raw = build_world(case)
        # Declaration order is semantic (field ordinals and rule ordering).
        # Do not sort the saved world or hash a reordered representation.
        world_bytes = (json.dumps(raw, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")
        (stage / "world.json").write_bytes(world_bytes)
        game = Game.compile(raw)
        state = game.initial_state()
        telemetry = Telemetry(game.spec)
        diagnostics = Diagnostics(game.spec, state)
        oracle = PoliticalAccounting(game.spec) if audit else None
        journal = Journal(game.spec) if events else None
        callback_cpu = callback_elapsed = 0.0
        audited = 0
        initial_digest = digest(state)
        if oracle:
            oracle.audit_ballots(state)
        with (stage / "daily.jsonl").open("w", encoding="utf-8") as daily, (
                stage / "lifecycles.jsonl").open("w", encoding="utf-8") as episodes:
            def sample(row):
                journal_line(daily, row)
                diagnostics.sample(row)

            def emit(row):
                journal_line(episodes, row)
                diagnostics.episode(row)

            life = Lifecycles(game.spec, state, emit)
            sample(telemetry.sample(state))
            # The journal is optional because it contains privileged data
            # and can grow large. Daily and lifecycle records always exist.
            from contextlib import nullcontext
            trace = ((stage / "events.jsonl").open("w", encoding="utf-8")
                     if events else nullcontext(None))
            with trace as stream:
                def on_step(event):
                    nonlocal audited, callback_cpu, callback_elapsed
                    cpu, wall = process_time(), perf_counter()
                    if oracle:
                        try:
                            oracle.audit_politics(event)
                        except AssertionError as exc:
                            raise RuntimeError(
                                f"accounting failed at revision {event.after.revision}: "
                                f"{event.command.symbolic} / {event.outcome}") from exc
                        audited += 1
                    life.step(event)
                    diagnostics.step(event)
                    row = telemetry.step(event)
                    if row is not None:
                        sample(row)
                    if journal:
                        journal_line(stream, journal.record(event))
                    callback_cpu += process_time() - cpu
                    callback_elapsed += perf_counter() - wall

                state, report = simulate(game, rounds=rounds, seed=case["seed"], on_step=on_step)
            if diagnostics.last["revision"] != state.revision:
                sample(telemetry.sample(state, partial=True))
            life.finish(state, reason="horizon" if report["finished"] else "activation_budget")
        metadata = dict(format=FORMAT, case=case, case_id=name, phase=case.get("phase", 5),
                        specification_sha256=sha256(world_bytes).hexdigest(),
                        initial_digest=initial_digest, python=sys.version,
                        platform=platform.platform(), provenance=provenance or revision(),
                        events=events, audit=audit, rounds=rounds)
        result = dict(metadata=metadata, simulation=report,
                      audited_activations=audited, callback_cpu_s=callback_cpu,
                      callback_elapsed_s=callback_elapsed,
                      simulation_excluding_callback_cpu_s=max(0.0, report["cpu_s"] - callback_cpu),
                      diagnostics=diagnostics.summary())
        write_json(stage / "summary.json", result)
        # Unique run directories, never overwrite a previous experiment.
        stage.rename(final)
        return result
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def worker(args):
    case, output, options = args
    return run_case(case, output, **options)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", help="bundled suite name or JSON path")
    parser.add_argument("--size", choices=SIZES, default="miniature")
    parser.add_argument("--phase", choices=(5, 6), type=int, default=5)
    parser.add_argument("--geography", choices=("legacy", "shuffled"), default="legacy")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--world-seed", type=int, default=7)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--failed-harvest", action="append", default=[])
    parser.add_argument("--closed-road", action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--rounds", type=int, default=1000000)
    parser.add_argument("--no-audit", action="store_true")
    parser.add_argument("--no-events", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.jobs < 1 or args.rounds < 0:
            raise ValueError("invalid jobs or rounds")
        if args.suite:
            path = Path(args.suite)
            if not path.is_file():
                path = ROOT / "suites" / (args.suite + ".json")
            cases = expand_suite(json.loads(path.read_text(encoding="utf-8")))
        else:
            cases = [validate_case(dict(size=args.size, days=args.days,
                     world_seed=args.world_seed, seed=args.seed, variant="baseline",
                     failed_harvests=args.failed_harvest, closed_roads=args.closed_road,
                     initial_overrides=[], **({"phase": args.phase} if args.phase != 5 else {}),
                     **({"geography": args.geography} if args.geography != "legacy" else {})))]
        if args.dry_run:
            print(canonical([dict(case=c, case_id=case_id(c)) for c in cases]))
            return 0
        args.output.mkdir(parents=True, exist_ok=True)
        collisions = [case_id(c) for c in cases if (args.output / case_id(c)).exists()]
        if collisions:
            raise FileExistsError("existing experiment cases: " + ", ".join(collisions))
        options = dict(audit=not args.no_audit, events=not args.no_events,
                       rounds=args.rounds, provenance=revision())
        work = [(case, args.output, options) for case in cases]
        failed = False
        def consume(results):
            nonlocal failed
            for result in results:
                report = result["simulation"]
                failed |= not report["finished"]
                print(canonical(dict(case_id=result["metadata"]["case_id"],
                                     case=result["metadata"]["case"],
                                     finished=report["finished"],
                                     cpu_s=report["cpu_s"],
                                     final_digest=report["final_digest"])), flush=True)
        if args.jobs == 1:
            consume(map(worker, work))
        else:
            with ProcessPoolExecutor(max_workers=args.jobs,
                                     mp_context=get_context("spawn")) as pool:
                consume(pool.map(worker, work))
        return 2 if failed else 0
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
