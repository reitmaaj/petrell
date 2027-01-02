"""Native Proteus mechanics adapter (native T, M and Lambda profiles).

The logical wire values are strings and proper lists. The game state
remains a native tree.
"""
from dataclasses import dataclass
import json
from pathlib import Path
from types import MappingProxyType
from .mechanics import (MechanicsError, Inconclusive, digest, strings,
                        PROTOCOL, envelope, unpack, play, dependency_identity)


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


@dataclass(frozen=True)
class _Prepared:
    native: tuple
    identity: str
    diagnostics: bool = False
    position_protocol: str | None = None


def _select(source_text, artifact):
    _, source, _ = _dependency()
    candidates = [x for x in source.parse(source_text)
                  if isinstance(x, source.Artifact) and x.name == artifact]
    if len(candidates) != 1:
        raise MechanicsError(f"select exactly one {artifact} artifact")
    return candidates[0].native


def prepare_controller(source_text, configuration, *, artifact="game",
                       limit=1_000_000, origin=None, diagnostics=False,
                       position_protocol=None):
    """Bind immutable input once. Checked execution routes apply to the residual."""
    core, _, relations = _dependency()
    from proteus_bootstrap import internal

    if type(limit) is not int or limit <= 0:
        raise MechanicsError("preparation limit must be positive")
    native = _select(source_text, artifact)
    if native[0] != "T":
        raise MechanicsError("configuration requires a T controller")
    language, depth, program = relations.parts(native)
    if language != "T" or depth is not None:
        raise MechanicsError("expected a T controller at codec depth zero")
    fixed = _encode(core, configuration)
    try:
        # S expects a binary pair, so the entire tail is the fixed argument.
        residual = core.run(internal.S, (program, fixed), limit).value
    except core.Limit as exc:
        raise Inconclusive("controller specialization exhausted its budget") from exc
    except core.Fault as exc:
        raise MechanicsError("controller specialization failed") from exc
    identity = digest(["configured-v2" if diagnostics else "configured-v1",
                       source_text, artifact, configuration,
                       origin, dependency_identity(internal)])
    if position_protocol is not None:
        if position_protocol != "position-v1":
            raise MechanicsError("invalid position protocol")
        identity = digest([identity, position_protocol])
    return _Prepared(relations.artifact("T", residual), identity, diagnostics,
                     position_protocol)


class Engine:
    def __init__(self, source_text, *, artifact="game", limit=1_000_000, route=None,
                 capabilities=None, max_calls=32):
        self.core, source, relations = _dependency()
        if type(limit) is not int or limit <= 0:
            raise MechanicsError("limit must be positive")
        self.diagnostics = isinstance(source_text, _Prepared) and source_text.diagnostics
        self.position_protocol = (source_text.position_protocol
                                  if isinstance(source_text, _Prepared) else None)
        self._position_cache = None
        if isinstance(source_text, _Prepared):
            native = source_text.native
            self.source_identity = source_text.identity
        else:
            native = _select(source_text, artifact)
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
            # Unpack the prepared artifact once. Re-decoding the same encoded
            # program on every observation dominates small native moves.
            _, depth, program = relations.parts(native)
            if depth is not None:
                raise MechanicsError("game controller must use codec depth zero")
            if self.language == "T":
                runtime = self.core
            else:
                from proteus_bootstrap import machine
                runtime = machine
                dependencies.append(machine)
            self.execute = lambda arg: runtime.run(program, arg, limit).value
        else:
            raise MechanicsError("unsupported native runtime: " + self.language)
        self.limit = limit
        if type(max_calls) is not int or max_calls < 0:
            raise MechanicsError("max_calls must be nonnegative")
        # Host supplies named, pure, versioned capabilities. No automatic
        # registry discovery or access to authoritative game state.
        self.capabilities = MappingProxyType(dict(capabilities or {}))
        for name, binding in self.capabilities.items():
            strings([name], "capability name")
            if (not isinstance(binding, tuple) or len(binding) != 2 or
                    not isinstance(binding[0], str) or not binding[0] or
                    not callable(binding[1])):
                raise MechanicsError("capability must be (version, callable)")
        self.max_calls = max_calls
        self.identity = "proteus-v3:" + digest([
            PROTOCOL, self.source_identity, limit, route, max_calls,
            sorted((name, binding[0]) for name, binding in self.capabilities.items()),
            dependency_identity(*dependencies)])

    def _invoke(self, *request):
        return self._invoke_native(_encode(self.core, request))

    def _invoke_native(self, request):
        try:
            result = self.execute(request)
        except self.core.Limit as exc:
            raise Inconclusive(str(exc)) from exc
        except (self.core.Fault, ValueError, RecursionError) as exc:
            raise MechanicsError("Proteus execution fault: " + str(exc)) from exc

        # Only negotiated operations reserve a diagnostic. In particular,
        # ordinary observations on the original protocol remain opaque.
        operation = request[0]
        diagnostic = (
            (self.diagnostics and operation in ("init", "turn", "advance"))
            or (self.position_protocol is not None and operation in (
                "init-position", "position", "advance-position", "observe-position", "resume"))
        )
        if diagnostic and isinstance(result, tuple) and result[0] == "!invalid":
            parts = _decode(self.core, result)
            if len(parts) != 2 or not isinstance(parts[1], str):
                raise MechanicsError("malformed formalism diagnostic")
            raise MechanicsError("invalid position: " + parts[1])
        return result

    def _call(self, operation, state, *args):
        return self._invoke(operation, _decode(self.core, state), *args)

    def _remember_position(self, state, reply):
        try:
            tag, actor, ids, payload = self.core.items(reply)
        except ValueError as exc:
            raise MechanicsError("malformed position summary") from exc
        if tag != "position" or (actor is not None and (not isinstance(actor, str) or not actor)):
            raise MechanicsError("malformed position summary")
        menu = strings(_decode(self.core, ids), "decisions")
        if (actor is None) != (not menu):
            raise MechanicsError("position summary disagrees with its menu")
        # Check that the successor can be serialized before publishing it.
        # The controller owns the payload, which never crosses the save boundary.
        _decode(self.core, state)
        summary = (actor, menu, payload)
        # One strong reference per engine. Identity works for native immutable
        # values and keeps a restored tuple on the validation path.
        self._position_cache = (state, summary)
        return summary

    def _position(self, state):
        cached = self._position_cache
        if cached is not None and cached[0] is state:
            return cached[1]
        return self._remember_position(state, self._call("position", state))

    def _with_position(self, operation, state, payload, *args):
        request = self.core.L(operation, state, payload,
                              *(_encode(self.core, arg) for arg in args))
        return self._invoke_native(request)

    def initialize(self):
        if self.position_protocol is None:
            return self._invoke("init")
        reply = self._invoke("init-position")
        try:
            tag, state, summary = self.core.items(reply)
        except ValueError as exc:
            raise MechanicsError("malformed position initialization") from exc
        if tag != "ok":
            raise MechanicsError("malformed position initialization")
        self._remember_position(state, summary)
        return state

    def turn(self, state):
        if self.position_protocol is not None:
            return self._position(state)[0]
        result = self._call("turn", state)
        if result is None:
            return None
        if not isinstance(result, str) or not result:
            raise MechanicsError("turn must return an actor or nil")
        return result

    def observe(self, state, actor):
        if self.position_protocol is not None:
            _, _, payload = self._position(state)
            result = self._with_position("observe-position", state, payload, actor)
        else:
            result = self._call("observe", state, actor)
        return _decode(self.core, result)

    def decisions(self, state, actor):
        if self.position_protocol is not None:
            owner, menu, _ = self._position(state)
            return menu if actor == owner else ()
        if self.turn(state) != actor or actor is None:
            return ()
        return strings(_decode(self.core, self._call("decisions", state, actor)),
                       "decisions")

    def advance(self, state, actor, decision):
        if self.position_protocol is not None:
            owner, menu, payload = self._position(state)
            if owner != actor or decision not in menu:
                raise MechanicsError("inadmissible decision")
            result = self._with_position("advance-position", state, payload, actor, decision)
        else:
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
            if parts and parts[0] == "ok":
                if self.position_protocol is not None and len(parts) == 3:
                    self._remember_position(parts[1], parts[2])
                    return parts[1]
                if self.position_protocol is None and len(parts) == 2:
                    self.turn(parts[1])
                    return parts[1]
                raise MechanicsError("malformed native transition result")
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
        raise AssertionError("unreachable")

    def snapshot(self, state):
        return envelope(self, _decode(self.core, state))

    def restore(self, snapshot):
        state = _encode(self.core, unpack(self, snapshot))
        if self.position_protocol is not None:
            self._remember_position(state, self._call("position", state))
        else:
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
