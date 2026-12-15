"""Host-facing profile port for independently evolving Proteus runtimes.

The registry does not certify arbitrary formalisms. A trusted upstream
profile supplies an admission verifier and native execution callback. Petrell
does not inspect native artifacts or dispatch on the formalism's language.
Only the observation/interaction port has a fixed wire algebra.
"""
from dataclasses import dataclass
from types import MappingProxyType

from .mechanics import MechanicsError, Inconclusive, digest, strings, envelope, unpack


def freeze(value):
    if isinstance(value, str):
        return value
    if isinstance(value, (tuple, list)):
        return tuple(freeze(v) for v in value)
    raise MechanicsError("profile wire values must be strings or proper lists")


def thaw(value):
    return value if isinstance(value, str) else [thaw(v) for v in value]


@dataclass(frozen=True)
class Prepared:
    # Provider-defined fingerprints of the actual native artifact and evidence.
    artifact_identity: str
    evidence_identity: str
    execute: object


@dataclass(frozen=True)
class Profile:
    name: str
    version: str
    prepare: object
    verify: object


class Registry:
    def __init__(self):
        self._profiles = {}

    def register(self, profile):
        if not isinstance(profile, Profile):
            raise MechanicsError("invalid native profile")
        strings([profile.name], "profile name")
        strings([profile.version], "profile version")
        if profile.name in self._profiles or not callable(profile.prepare) or not callable(profile.verify):
            raise MechanicsError("duplicate or invalid native profile")
        self._profiles[profile.name] = profile

    def admit(self, name, artifact, evidence, *, limit=1000000, capabilities=None, max_calls=32):
        if name not in self._profiles:
            raise MechanicsError("unregistered native profile")
        if type(limit) is not int or limit <= 0:
            raise MechanicsError("invalid execution limit")
        profile = self._profiles[name]
        prepared = profile.prepare(artifact, evidence)
        if not isinstance(prepared, Prepared) or not callable(prepared.execute):
            raise MechanicsError("profile did not prepare a native artifact")
        strings([prepared.artifact_identity], "artifact fingerprint")
        strings([prepared.evidence_identity], "evidence fingerprint")
        # Require the profile verifier to bind the exact prepared executable
        # and artifact/evidence. Loading a profile alone is not certification.
        if profile.verify(artifact, evidence, prepared) is not True:
            raise MechanicsError("upstream profile verifier did not admit artifact")
        return Engine(profile, prepared, limit, capabilities, max_calls)


class Engine:
    """A native controller implementing the common mechanics wire operations."""
    def __init__(self, profile, prepared, limit, capabilities, max_calls):
        self.language = profile.name
        self._execute = prepared.execute
        self.limit = limit
        if type(max_calls) is not int or max_calls < 0:
            raise MechanicsError("invalid call budget")
        bindings = dict(capabilities or {})
        for name, binding in bindings.items():
            strings([name], "capability name")
            if (not isinstance(binding, tuple) or len(binding) != 2 or
                    not isinstance(binding[0], str) or not binding[0] or
                    not callable(binding[1])):
                raise MechanicsError("invalid capability binding")
        self.capabilities = MappingProxyType(bindings)
        self.max_calls = max_calls
        self.identity = "proteus-profile-v1:" + digest([
            profile.name, profile.version, prepared.artifact_identity,
            prepared.evidence_identity, limit, max_calls,
            sorted((name, value[0]) for name, value in bindings.items())])

    def invoke(self, *request):
        # Execution callback is responsible for respecting the native limit
        # and reporting resource exhaustion as Inconclusive.
        return freeze(self._execute(freeze(request), self.limit))

    def initialize(self):
        return self.invoke("init")

    def turn(self, state):
        result = self.invoke("turn", state)
        if result == ():
            return None
        if not isinstance(result, str) or not result:
            raise MechanicsError("invalid native actor")
        return result

    def observe(self, state, actor):
        return thaw(self.invoke("observe", state, actor))

    def decisions(self, state, actor):
        if actor is None or self.turn(state) != actor:
            return ()
        return strings(self.invoke("decisions", state, actor), "native decisions")

    def advance(self, state, actor, decision):
        if decision not in self.decisions(state, actor):
            raise MechanicsError("inadmissible native decision")
        result = self.invoke("advance", state, actor, decision)
        for calls in range(self.max_calls + 1):
            if isinstance(result, tuple) and len(result) == 2 and result[0] == "ok":
                after = result[1]
                self.turn(after)
                return after
            if result == ("reject",):
                raise MechanicsError("native transition rejected")
            if not isinstance(result, tuple) or len(result) != 4 or result[0] != "call":
                raise MechanicsError("invalid native transition result")
            if calls == self.max_calls:
                raise Inconclusive("native capability budget exhausted")
            _, name, argument, continuation = result
            if not isinstance(name, str) or name not in self.capabilities:
                raise MechanicsError("unknown capability")
            _, compute = self.capabilities[name]
            reply = compute(thaw(argument))
            if reply is None:
                raise Inconclusive("capability returned no result")
            result = self.invoke("resume", continuation, freeze(reply))
        raise AssertionError("unreachable")

    def snapshot(self, state):
        return envelope(self, thaw(state))

    def restore(self, snapshot):
        state = freeze(unpack(self, snapshot))
        self.turn(state)
        return state
