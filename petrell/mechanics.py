"""Experimental representation-independent host boundary.

Engines own the specification, opaque state, turn, observations, admission
and transition semantics. The host only transports local decisions.
"""
from dataclasses import dataclass
import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Protocol


class MechanicsError(ValueError):
    """Invalid specification, decision or incompatible engine result."""


class Inconclusive(MechanicsError):
    """Execution exhausted its budget; no transition was committed."""


class MechanicsEngine(Protocol):
    identity: str

    def initialize(self) -> Any: ...
    def turn(self, state: Any) -> Any: ...
    def observe(self, state: Any, actor: str) -> Any: ...
    def decisions(self, state: Any, actor: str) -> tuple: ...
    def advance(self, state: Any, actor: str, decision: str) -> Any: ...
    def snapshot(self, state: Any) -> dict: ...
    def restore(self, snapshot: dict) -> Any: ...


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True,
        separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def dependency_identity(*modules):
    """Fingerprint imported adapter dependencies and their checkout revisions.

    For a git checkout, include tracked worktree changes in addition to HEAD.
    Installed modules without git metadata retain a source-file fingerprint,
    not a claim of full distribution reproducibility.
    """
    sources, roots = [], {}
    for module in modules:
        path = Path(module.__file__).resolve()
        sources.append((module.__name__, hashlib.sha256(path.read_bytes()).hexdigest()))
        try:
            root = subprocess.check_output(
                ["git", "-C", str(path.parent), "rev-parse", "--show-toplevel"],
                stderr=subprocess.DEVNULL, timeout=5).decode().strip()
            if root not in roots:
                head = subprocess.check_output(
                    ["git", "-C", root, "rev-parse", "HEAD"],
                    stderr=subprocess.DEVNULL, timeout=5).decode().strip()
                diff = subprocess.check_output(
                    ["git", "-C", root, "diff", "--binary", "HEAD"],
                    stderr=subprocess.DEVNULL, timeout=10)
                roots[root] = (head, hashlib.sha256(diff).hexdigest())
        except (OSError, subprocess.SubprocessError):
            continue
    return digest([sorted(sources), sorted(roots.values())])


def strings(value, label):
    if (not isinstance(value, (list, tuple)) or
            any(not isinstance(x, str) or not x for x in value) or
            len(set(value)) != len(value)):
        raise MechanicsError(label + " must contain distinct nonempty strings")
    return tuple(value)


PROTOCOL = 1


def envelope(engine, state):
    return {"protocol": PROTOCOL, "engine": engine.identity, "state": state}


def unpack(engine, snapshot):
    if (not isinstance(snapshot, dict) or set(snapshot) !=
            {"protocol", "engine", "state"} or type(snapshot["protocol"]) is not int or snapshot["protocol"] != PROTOCOL
            or snapshot["engine"] != engine.identity):
        raise MechanicsError("snapshot belongs to another engine/specification")
    return snapshot["state"]


@dataclass
class Session:
    engine: MechanicsEngine
    state: Any

    @classmethod
    def start(cls, engine):
        return cls(engine, engine.initialize())

    def act(self, actor, decision):
        if self.engine.turn(self.state) != actor or actor is None:
            raise MechanicsError("actor does not own the current turn")
        if decision not in self.engine.decisions(self.state, actor):
            raise MechanicsError("decision was not offered")
        after = self.engine.advance(self.state, actor, decision)
        # No publication until the operation returns successfully.
        self.state = after


def play(loader, argv=None):
    cli = argparse.ArgumentParser(description="Experimental mechanics engine")
    cli.add_argument("specification", type=Path)
    cli.add_argument("--moves", nargs="*", help="noninteractive decision IDs")
    cli.add_argument("--max-turns", type=int, default=1000)
    args = cli.parse_args(argv)
    if args.max_turns < 0:
        cli.error("--max-turns must be nonnegative")
    try:
        session = Session.start(loader(args.specification))
        moves = iter(args.moves) if args.moves is not None else None
        last_actor = None
        for _ in range(args.max_turns):
            engine, state = session.engine, session.state
            actor = engine.turn(state)
            if actor is None:
                if last_actor is not None:
                    print(last_actor, json.dumps(engine.observe(state, last_actor), ensure_ascii=False))
                print("finished")
                return 0
            print(actor, json.dumps(engine.observe(state, actor), ensure_ascii=False))
            options = engine.decisions(state, actor)
            if not options:
                raise MechanicsError("nonterminal turn without decisions")
            print("choices:", ", ".join(options))
            if moves is None:
                try:
                    choice = input("> ")
                except EOFError:
                    return 0
            else:
                choice = next(moves, None)
                if choice is None:
                    raise MechanicsError("script ended before game termination")
            session.act(actor, choice)
            last_actor = actor
        if session.engine.turn(session.state) is None:
            if last_actor is not None:
                print(last_actor, json.dumps(session.engine.observe(session.state, last_actor), ensure_ascii=False))
            print("finished")
            return 0
        raise Inconclusive("turn budget exhausted")
    except (MechanicsError, ImportError, OSError, ValueError) as exc:
        cli.exit(1, str(exc) + "\n")
