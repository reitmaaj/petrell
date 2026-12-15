"""Bind named native Proteus calls to explicit Petrell computation providers.

Only the payload crosses the port. The host chooses the capability, provider,
representation and mandatory limits; the native controller chooses when to
call and whether a reply establishes a valid move.
"""
import json

from .core import Limits, Request, Value
from ..mechanics import MechanicsError, digest


def bind(registry, *, provider, operation, representation, version, limits=None):
    if not all(isinstance(s, str) and s for s in
               (provider, operation, representation, version)):
        raise MechanicsError("invalid computation binding")
    limits = {} if limits is None else dict(limits)
    try:
        budget = Limits(**limits)
    except (TypeError, ValueError) as exc:
        raise MechanicsError("invalid computation limits") from exc
    if not registry.supports(provider, operation, representation, budget):
        raise MechanicsError("unsupported computation binding or mandatory limit")
    identity = digest([provider, operation, representation, version, limits])

    def invoke(argument):
        # JSON is a transport for this particular capability, not a game IR.
        if not isinstance(argument, str):
            raise MechanicsError("computation payload must be a JSON string")
        value = Value.of(json.loads(argument))
        request = Request(digest([identity, value.unpack()]), operation,
                          representation, value, budget)
        response = registry.compute(provider, request)
        # Even unknown/timeouts are explicit responses. The native controller
        # decides whether to retry, reject, or use a separately checked result.
        return [response.status.value, response.outcome or "",
                response.payload.data.decode("utf-8"),
                response.evidence.data.decode("utf-8")]

    return identity, invoke


def bindings(spec, registry=None):
    if not isinstance(spec, dict):
        raise MechanicsError("capability bindings must be a mapping")
    if registry is None:
        from .providers import standard_registry
        registry = standard_registry()
    return {name: bind(registry, **description) for name, description in spec.items()}
