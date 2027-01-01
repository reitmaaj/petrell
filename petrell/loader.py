"""Checked modular input for trusted game packages. No game-specific dispatch."""
from dataclasses import dataclass
import json
from pathlib import Path

from proteus_bootstrap import core, native_utf8
from proteus_bootstrap.modular_parsing import reader, storage, system

from .mechanics import Inconclusive, MechanicsError


class Reader:
    """Build the self-reader once and use it to admit explicit grammar sets."""

    def __init__(self, *, limit=250_000_000):
        if type(limit) is not int or limit <= 0:
            raise MechanicsError("reader limit must be positive")
        self.limit = limit
        self.program = system.program()
        assets = Path(core.__file__).resolve().parents[1] / "examples/modular_parsing"
        seed = storage.loads((assets / "stage0.json").read_bytes())
        grammar = (assets / "reference/grammar.mg").read_bytes()
        self.grammar = self._run("self-grammar",
                                 system.build_request(seed, [grammar], "Grammar"))

    def _run(self, operation, request):
        try:
            response = core.run(self.program, request, self.limit).value
            tag, value, *rest = core.items(response)
        except core.Limit as exc:
            raise Inconclusive(f"{operation} exhausted its preparation budget") from exc
        except (core.Fault, ValueError) as exc:
            raise MechanicsError(f"{operation} fault: {exc}") from exc
        if tag != "ok":
            raise MechanicsError(f"{operation} rejected: {value}")
        return value

    def request(self, operation, *args):
        return self._run(operation, system.request(operation, *args))

    def build(self, modules, root, encoding="plain"):
        if not modules or any(not isinstance(m, bytes) for m in modules):
            raise MechanicsError("expected grammar module bytes")
        return self._run("build", system.build_request(self.grammar, modules, root, encoding))

    def read(self, machine, raw):
        if not isinstance(raw, bytes):
            raise MechanicsError("expected original scenario bytes")
        # The native read operation performs parse and independent replay.
        return self.request("read", machine, native_utf8.transport(raw))


def text_tree(checked):
    """Change only the scalar encoding of a checked tree, preserving tag order.

    Each frame holds the label, a native parts iterator and its converted prefix.
    Iteration avoids imposing the host recursion limit on a deep parsed tree.
    """
    def frame(node):
        name, parts = core.items(node)
        return reader.text(name), core.items(parts), []

    stack = [frame(checked)]
    while stack:
        name, parts, converted = stack[-1]
        part = next(parts, None)
        if part is None:
            node = core.L(name, core.L(*converted))
            stack.pop()
            if not stack:
                return node
            stack[-1][2].append(core.L("child", node))
            continue
        tag, value = core.items(part)
        if tag == "child":
            stack.append(frame(value))
        elif tag == "char":
            converted.append(core.L(tag, chr(native_utf8.integer(value))))
        else:
            raise MechanicsError(f"unknown reader part {tag!r}")


@dataclass(frozen=True)
class Package:
    scenario: bytes
    grammars: tuple
    root: str
    encoding: str
    translator: str
    controller: str

    @classmethod
    def open(cls, manifest):
        path = Path(manifest)
        spec = json.loads(path.read_bytes())
        required = {"scenario", "grammars", "root", "encoding", "translator", "controller"}
        if not isinstance(spec, dict) or set(spec) != required:
            raise MechanicsError("invalid package fields")
        modules = spec["grammars"]
        if not isinstance(modules, list) or not modules:
            raise MechanicsError("expected a nonempty grammar list")
        if not all(isinstance(s, str) and s for s in [*modules, spec["root"]]):
            raise MechanicsError("invalid module or root")
        if spec["encoding"] not in ("plain", "canonical"):
            raise MechanicsError("invalid grammar encoding")

        base = path.resolve().parent

        def read(name):
            if not isinstance(name, str) or not name or Path(name).is_absolute():
                raise MechanicsError("expected package-relative path")
            target = (base / name).resolve()
            if not target.is_relative_to(base):
                raise MechanicsError("file outside package")
            return target.read_bytes()

        return cls(read(spec["scenario"]), tuple(map(read, modules)),
                   spec["root"], spec["encoding"],
                   read(spec["translator"]).decode("utf-8"),
                   read(spec["controller"]).decode("utf-8"))

    def checked_tree(self, service):
        machine = service.build(self.grammars, self.root, self.encoding)
        return service.read(machine, self.scenario)
