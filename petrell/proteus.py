"""Native Proteus mechanics adapter (native T, M and Lambda profiles).

Only this module imports Proteus. The logical wire values are strings and
proper lists; the game state is a native tree, not a Petrell rule language.
"""
import json
from pathlib import Path
from .mechanics import (MechanicsError, Inconclusive, digest, strings,
                        envelope, unpack, play, dependency_identity)


def _dependency():
    try:
        from proteus_bootstrap import core, source, relations
    except ImportError as exc:
        raise MechanicsError("Proteus unavailable; put its checkout on PYTHONPATH") from exc
    return core, source, relations


def _encode(core, value):
    if isinstance(value, str):
        return value
    if isinstance(value, (tuple, list)):
        return core.L(*(_encode(core, x) for x in value))
    raise MechanicsError("Proteus port accepts only strings and proper lists")


def _decode(core, value):
    if isinstance(value, str):
        return value
    try:
        return [_decode(core, x) for x in core.items(value)]
    except (ValueError, RecursionError) as exc:
        raise MechanicsError("malformed Proteus list") from exc


class Engine:
    def __init__(self, source_text, *, artifact="game", limit=1000000, route=None, capabilities=None, max_calls=32):
        self.core, source, relations = _dependency()
        if type(limit) is not int or limit <= 0:
            raise MechanicsError("limit must be positive")
        candidates = [x for x in source.parse(source_text)
                      if isinstance(x, source.Artifact) and x.name == artifact]
        if len(candidates) != 1:
            raise MechanicsError("select exactly one game artifact")
        native = candidates[0].native
        self.source_identity = digest([source_text, artifact])
        self.route = route
        dependencies = [self.core, source, relations]
        if route is not None:
            edges = source.parse_route(route)
            if native[0] != "T" or edges not in (("TM",), ("TL",)):
                raise MechanicsError("supported checked routes: T via TM or TL")
            if edges == ("TL",):
                from proteus_bootstrap import extension_demo as extension
                dependencies.append(extension)
                _, kernel, _, _ = extension.setup()
                invoke = lambda op, arg: extension.invoke(kernel, op, arg)
            else:
                kernel = relations.artifact("T", relations.KERNEL)
                invoke = lambda op, arg: relations.invoke(kernel, op, arg)
            native = source.checked_translation(invoke, native, edges)
        self.language = native[0]
        if self.language == "Lambda":
            from proteus_bootstrap import extension_demo as extension
            dependencies.append(extension)
            runner = extension.data("lambda-runner")
            module = extension.native(native)
            self.execute = lambda arg: extension.execute_lambda(runner, module, arg, limit)
        elif self.language in ("T", "M"):
            self.execute = lambda arg: relations.execute(native, arg, limit)
        else:
            raise MechanicsError("unsupported native runtime: " + self.language)
        self.limit = limit
        if type(max_calls) is not int or max_calls < 0:
            raise MechanicsError("max_calls must be nonnegative")
        # Host supplies named, pure, versioned capabilities. No automatic
        # registry discovery or access to authoritative game state.
        self.capabilities = dict(capabilities or {})
        for name, binding in self.capabilities.items():
            strings([name], "capability name")
            if (not isinstance(binding, tuple) or len(binding) != 2 or
                    not isinstance(binding[0], str) or not binding[0] or
                    not callable(binding[1])):
                raise MechanicsError("capability must be (version, callable)")
        self.max_calls = max_calls
        self.identity = "proteus-v2:" + digest([
            source_text, artifact, limit, route, max_calls,
            sorted((name, binding[0]) for name, binding in self.capabilities.items()),
            dependency_identity(*dependencies)])

    def _invoke(self, *request):
        try:
            return self.execute(_encode(self.core, request))
        except self.core.Limit as exc:
            raise Inconclusive(str(exc)) from exc
        except (self.core.Fault, ValueError, RecursionError) as exc:
            raise MechanicsError("Proteus execution fault: " + str(exc)) from exc

    def _call(self, operation, state, *args):
        return self._invoke(operation, _decode(self.core, state), *args)

    def initialize(self):
        return self._invoke("init")

    def turn(self, state):
        result = self._call("turn", state)
        if result is None:
            return None
        if not isinstance(result, str) or not result:
            raise MechanicsError("turn must return an actor or nil")
        return result

    def observe(self, state, actor):
        return _decode(self.core, self._call("observe", state, actor))

    def decisions(self, state, actor):
        if self.turn(state) != actor or actor is None:
            return ()
        return strings(_decode(self.core, self._call("decisions", state, actor)),
                       "decisions")

    def advance(self, state, actor, decision):
        if decision not in self.decisions(state, actor):
            raise MechanicsError("inadmissible decision")
        result = self._call("advance", state, actor, decision)
        # A native controller may suspend with [call, name, input, continuation].
        # Only advance may request a capability. A pure capability sees exactly
        # the requested input, never the state or observation database.
        for calls in range(self.max_calls + 1):
            try:
                parts = tuple(self.core.items(result))
            except ValueError as exc:
                raise MechanicsError("malformed native transition result") from exc
            if len(parts) == 2 and parts[0] == "ok":
                after = parts[1]
                break
            if parts == ("reject",):
                raise MechanicsError("native transition rejected")
            if len(parts) != 4 or parts[0] != "call" or not isinstance(parts[1], str):
                raise MechanicsError("malformed native transition result")
            if calls == self.max_calls:
                raise Inconclusive("capability call budget exhausted")
            name, argument, continuation = parts[1:]
            if name not in self.capabilities:
                raise MechanicsError("unavailable capability: " + name)
            _, compute = self.capabilities[name]
            try:
                reply = compute(_decode(self.core, argument))
                # None is reserved for an inconclusive provider result.
                if reply is None:
                    raise Inconclusive("capability returned no result: " + name)
                _encode(self.core, reply)
            except (MechanicsError, Inconclusive):
                raise
            except Exception as exc:
                raise MechanicsError("capability failed: " + name) from exc
            result = self._invoke("resume", _decode(self.core, continuation), reply)
        else:
            raise AssertionError("unreachable")
        self.turn(after)
        return after

    def snapshot(self, state):
        return envelope(self, _decode(self.core, state))

    def restore(self, snapshot):
        state = _encode(self.core, unpack(self, snapshot))
        self.turn(state)
        return state


def load(path):
    path = Path(path)
    if path.suffix == ".json":
        spec = json.loads(path.read_text(encoding="utf-8"))
        if "capabilities" in spec:
            raise MechanicsError("supply trusted capabilities via the Python API")
        return Engine((path.parent / spec["source"]).read_text(encoding="utf-8"),
                      artifact=spec.get("artifact", "game"),
                      route=spec.get("route"), limit=spec.get("limit", 1000000),
                      max_calls=spec.get("max_calls", 32))
    return Engine(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    raise SystemExit(play(load))
