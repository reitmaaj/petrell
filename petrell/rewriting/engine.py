"""Native rewriting, with a small typed interactive protocol.

Scenario code is trusted. Maude's interpreter is process-global: load one
scenario per process. Result limits do not bound native computation time.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random


class RewriteError(RuntimeError):
    pass


@dataclass(frozen=True)
class Scenario:
    module: str
    sources: tuple
    initial: str
    strategy: str
    digest: str

    @classmethod
    def load(cls, path):
        path = Path(path)
        raw = path.read_bytes()
        data = json.loads(raw)
        sources = []
        digest = hashlib.sha256(raw)
        for name in data["sources"]:
            source = (path.parent / name).read_bytes()
            digest.update(len(source).to_bytes(8, "big"))
            digest.update(source)
            sources.append(source.decode("utf-8"))
        if not sources:
            raise RewriteError("no Maude sources")
        return cls(data["module"], tuple(sources), data.get("initial", "initial"),
                   data.get("strategy", "resolve"), digest.hexdigest())


_native = None
_loaded = None


def _module(scenario):
    global _native, _loaded
    if _native is None:
        try:
            import maude
        except ImportError as exc:
            raise RewriteError("Install the optional 'maude' package") from exc
        maude.init(advise=False)
        maude.setAllowFiles(False)
        maude.setAllowDir(False)
        maude.setAllowProcesses(False)
        _native = maude
    if _loaded is None:
        # Even a failed load may have changed the interpreter.
        _loaded = scenario.digest
        for source in scenario.sources:
            if _native.input(source) is False:
                raise RewriteError("Maude rejected a scenario source")
    elif _loaded != scenario.digest:
        raise RewriteError("load a different scenario in a fresh process")
    module = _native.getModule(scenario.module)
    if module is None:
        raise RewriteError("unknown module: " + scenario.module)
    return module


def _ground(term):
    stack = [term]
    while stack:
        node = stack.pop()
        if node.getVarName():
            return False
        stack.extend(node.arguments())
    return True


def _typed(term, sort):
    if term is None:
        raise RewriteError("term did not parse")
    if not _ground(term):
        raise RewriteError("expected a ground term")
    term.reduce()
    if str(term.getSort()) != sort:
        raise RewriteError("expected " + sort + ", got " + str(term.getSort()))
    return term


class Engine:
    """Interactive adapter; all scenario semantics reside in Maude."""

    def __init__(self, scenario, *, seed=0, limit=256):
        if type(limit) is not int or limit < 1:
            raise ValueError("positive result limit required")
        self.scenario = scenario
        self.module = _module(scenario)
        self.strategy = self.module.parseStrategy(scenario.strategy)
        if self.strategy is None:
            raise RewriteError("invalid resolution strategy")
        self.limit = limit
        self.random = random.Random(seed)
        self.state = self.term(scenario.initial, "World")
        self.sequence = 0

    def term(self, text, sort):
        return _typed(self.module.parseTerm(text), sort)

    def call(self, name, sort, *args):
        return self.term(name + "(" + ", ".join("(" + str(a) + ")" for a in args) + ")", sort)

    def actor(self):
        return self.call("turn", "Actor", self.state)

    def finished(self):
        return self.actor().equal(self.term("finished", "Actor"))

    def observation(self):
        return self.call("observe", "View", self.state, self.actor())

    def intentions(self):
        """Menus depend on the view, never on a full-world successor search."""
        tail = self.call("options", "Choices", self.observation())
        nil = self.term("nil", "Choices")
        result = []
        while not tail.equal(nil):
            args = list(tail.arguments())
            if len(args) != 2:
                raise RewriteError("invalid Choices constructor")
            action = _typed(args[0], "Action")
            rest = _typed(args[1], "Choices")
            if not tail.equal(self.call("cons", "Choices", action, rest)):
                raise RewriteError("invalid Choices constructor")
            tail = rest
            if any(action.equal(old) for old in result):
                raise RewriteError("duplicate intention")
            if len(result) == self.limit:
                raise RewriteError("intention limit exceeded")
            result.append(action)
        return tuple(result)

    def outcomes(self, index):
        if self.finished():
            raise RewriteError("game finished")
        menu = self.intentions()
        if type(index) is not int or not 0 <= index < len(menu):
            raise RewriteError("invalid intention index")
        pending = self.call("request", "World", self.state, self.actor(), menu[index])
        results = []
        for term, _rewrites in pending.srewrite(self.strategy):
            if len(results) == self.limit:
                raise RewriteError("resolution result limit exceeded")
            results.append(_typed(term.copy(), "World"))
        if not results:
            raise RewriteError("resolution strategy failed")
        return menu[index], tuple(results)

    def step(self, index, *, outcome=None):
        """Commit a complete strategy result, or leave state unchanged."""
        action, results = self.outcomes(index)
        if outcome is None:
            outcome = self.random.randrange(len(results))
        if type(outcome) is not int or not 0 <= outcome < len(results):
            raise RewriteError("invalid outcome index")
        new = results[outcome]
        record = {"theory": self.scenario.digest, "sequence": self.sequence,
                  "pre": str(self.state), "actor": str(self.actor()),
                  "intention": str(action), "index": index,
                  "outcome": outcome, "post": str(new)}
        self.state = new
        self.sequence += 1
        return record

    def replay(self, record):
        if (record.get("theory") != self.scenario.digest or
                record.get("sequence") != self.sequence or
                not self.state.equal(self.term(record["pre"], "World")) or
                str(self.actor()) != record["actor"]):
            raise RewriteError("journal precondition mismatch")
        action, results = self.outcomes(record["index"])
        outcome = record["outcome"]
        if (str(action) != record["intention"] or type(outcome) is not int or
                not 0 <= outcome < len(results) or
                not results[outcome].equal(self.term(record["post"], "World"))):
            raise RewriteError("journal derivation mismatch")
        self.state = results[outcome]
        self.sequence += 1

    def successors(self, term=None):
        """Raw one-rule witnesses, not player-visible options."""
        subject = self.state.copy() if term is None else term.copy()
        for index, (result, subst, _context, rule) in enumerate(subject.apply(None)):
            if index == self.limit:
                raise RewriteError("successor limit exceeded")
            yield (_typed(result.copy(), "World"), str(rule.getLabel()), str(subst))

    def explore(self, predicate, *, depth=8, states=1000):
        """Bounded BFS over committed interactive states; no proof on cutoff."""
        if depth < 0 or states < 1:
            raise ValueError("invalid exploration bound")
        saved = self.state
        seen = [saved]
        queue = [(saved, 0)]
        truncated = False
        try:
            while queue:
                current, level = queue.pop(0)
                self.state = current
                result = self.call(predicate, "Bool", current)
                if str(result) == "false":
                    return {"status": "counterexample", "state": str(current),
                            "states": len(seen)}
                if str(result) != "true":
                    raise RewriteError("predicate failed to reduce to a Boolean")
                if self.finished():
                    continue
                for index in range(len(self.intentions())):
                    for child in self.outcomes(index)[1]:
                        if any(child.equal(old) for old in seen):
                            continue
                        if level == depth or len(seen) == states:
                            truncated = True
                            continue
                        seen.append(child)
                        queue.append((child, level + 1))
            return {"status": "bounded" if truncated else "exhausted",
                    "states": len(seen)}
        finally:
            self.state = saved
