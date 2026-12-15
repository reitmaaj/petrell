"""Transport and execution contracts; no dependency on a world formalism."""
from __future__ import annotations

from dataclasses import dataclass, fields
from enum import Enum
import json
import math
from typing import Protocol


def _check_json(value):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float and math.isfinite(value):
        return
    if type(value) in (list, tuple):
        for item in value:
            _check_json(item)
        return
    if type(value) is dict and all(type(k) is str for k in value):
        for item in value.values():
            _check_json(item)
        return
    raise ValueError("not a finite JSON value")


def _encode(value):
    _check_json(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


@dataclass(frozen=True)
class Value:
    """Immutable canonical JSON bytes. Decoding always returns a fresh object."""
    data: bytes

    def __post_init__(self):
        if type(self.data) is not bytes or _encode(json.loads(self.data)) != self.data:
            raise ValueError("value must contain canonical JSON")

    @classmethod
    def of(cls, value):
        return cls(_encode(value))

    def unpack(self):
        return json.loads(self.data)


NULL = Value.of(None)


@dataclass(frozen=True)
class Limits:
    timeout_ms: int | None = None
    memory_bytes: int | None = None
    work_budget: int | None = None
    output_bytes: int | None = None
    seed: int | None = None

    def __post_init__(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if value is not None and (type(value) is not int or
                                      value < (0 if f.name == "seed" else 1)):
                raise ValueError("invalid limit: " + f.name)


class ExecutionStatus(str, Enum):
    COMPLETED = "completed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    ERROR = "error"


@dataclass(frozen=True)
class Request:
    id: str
    operation: str
    representation: str
    payload: Value
    limits: Limits = Limits()

    def __post_init__(self):
        if not all(type(v) is str and v for v in
                   (self.id, self.operation, self.representation)):
            raise ValueError("invalid request identifiers")
        if not isinstance(self.payload, Value) or not isinstance(self.limits, Limits):
            raise ValueError("invalid request payload or limits")


@dataclass(frozen=True)
class Response:
    request_id: str
    status: ExecutionStatus
    outcome: str | None = None
    payload: Value = NULL
    evidence: Value = NULL

    def __post_init__(self):
        if type(self.request_id) is not str or not self.request_id:
            raise ValueError("invalid response ID")
        if not isinstance(self.status, ExecutionStatus):
            raise ValueError("invalid execution status")
        if self.outcome is not None and (type(self.outcome) is not str or not self.outcome):
            raise ValueError("invalid outcome")
        if not isinstance(self.payload, Value) or not isinstance(self.evidence, Value):
            raise ValueError("invalid response values")
        if self.status is ExecutionStatus.COMPLETED and self.outcome is None:
            raise ValueError("completed response requires an outcome")


@dataclass(frozen=True)
class Capability:
    operation: str
    representation: str
    limits: frozenset[str] = frozenset()

    def __post_init__(self):
        if not all(type(v) is str and v for v in (self.operation, self.representation)):
            raise ValueError("invalid capability identifiers")
        if not isinstance(self.limits, frozenset) or self.limits - {
            f.name for f in fields(Limits)
        }:
            raise ValueError("invalid capability limits")


class Provider(Protocol):
    def capabilities(self) -> tuple[Capability, ...]: ...
    def compute(self, request: Request) -> Response: ...


def failure(request, reason):
    return Response(request.id, ExecutionStatus.ERROR, evidence=Value.of({"reason": reason}))


class Registry:
    """Explicit named providers; unsupported mandatory limits fail closed.

    The output cap is checked by the registry. Other supported limits are
    cooperative provider contracts, not hard process isolation.
    """
    def __init__(self):
        self._providers = {}

    def register(self, name, provider: Provider):
        if type(name) is not str or not name or name in self._providers:
            raise ValueError("invalid or duplicate provider")
        caps = tuple(provider.capabilities())
        if not caps or not all(isinstance(c, Capability) for c in caps):
            raise ValueError("invalid capabilities")
        keys = {(c.operation, c.representation): c for c in caps}
        if len(keys) != len(caps):
            raise ValueError("duplicate capabilities")
        self._providers[name] = (provider, keys)

    def supports(self, name, operation, representation, limits=Limits()):
        entry = self._providers.get(name)
        cap = None if entry is None else entry[1].get((operation, representation))
        required = {f.name for f in fields(limits)
                    if getattr(limits, f.name) is not None} - {"output_bytes"}
        return cap is not None and required <= cap.limits

    def compute(self, name, request):
        if not self.supports(name, request.operation, request.representation,
                             request.limits):
            response = failure(request, "unsupported provider, operation, representation or limit")
        else:
            try:
                response = self._providers[name][0].compute(request)
                if not isinstance(response, Response) or response.request_id != request.id:
                    response = failure(request, "invalid provider response")
            except Exception as exc:
                # Do not export arbitrary provider exception text into player views.
                response = failure(request, type(exc).__name__)
        cap = request.limits.output_bytes
        if cap is not None and len(response.payload.data) + len(response.evidence.data) > cap:
            # The fixed protocol envelope is exempt; two null values occupy 8 bytes.
            return Response(request.id, ExecutionStatus.ERROR)
        return response
