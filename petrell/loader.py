"""Checked modular input for trusted game packages. No game-specific dispatch."""
from dataclasses import dataclass
from functools import lru_cache
import json
import marshal
import re
from pathlib import Path
import sys

try:
    from proteus_bootstrap import core, native_utf8, relations
    from proteus_bootstrap.modular_parsing import reader, storage, system
except ImportError as exc:
    if __name__ == "__main__":
        raise SystemExit(f"Proteus unavailable ({exc}). Put the checkout from "
                         "proteus.rev on PYTHONPATH and retry.") from None
    raise

from .admitted_cache import ArtifactCache, FORMAT, cache_directory
from .mechanics import Inconclusive, MechanicsError, dependency_identity, digest, play, strings
from .mechanics_network import Network
from .mechanics_ports import proteus_port
from .proteus import Engine, _decode, _select, prepare_controller


PREPARATION_LIMIT = 250_000_000


def _inputs():
    assets = Path(core.__file__).resolve().parents[1] / "examples/modular_parsing"
    # Also fingerprint the running checkout. A compatibility job can use a
    # different revision from the pin, or a checkout with tracked changes.
    pin = Path(__file__).resolve().parents[1] / "proteus.rev"
    return (pin.read_text(encoding="ascii").strip(),
            dependency_identity(core, native_utf8, system, reader, storage),
            (assets / "stage0.json").read_bytes(),
            (assets / "reference/grammar.mg").read_bytes())


@lru_cache(maxsize=2)
def _bootstrap(inputs, limit, directory=None):
    return Reader(limit=limit, _assets=inputs, _directory=directory)


def reader_service(limit=PREPARATION_LIMIT):
    """Reuse only admitted reader tables. Recheck source inputs on each load."""
    if type(limit) is not int or limit <= 0:
        raise MechanicsError("reader limit must be positive")
    return _bootstrap(_inputs(), limit, cache_directory())


class Reader:
    """Build the self-reader once and use it to admit explicit grammar sets."""

    def __init__(self, *, limit=PREPARATION_LIMIT, _assets=None, _directory=None):
        if type(limit) is not int or limit <= 0:
            raise MechanicsError("reader limit must be positive")
        self.limit = limit
        self.program = system.program()
        pin, revision, seed_bytes, grammar = _assets or _inputs()
        self.identity = digest([pin, revision, seed_bytes.hex(), grammar.hex()])
        self._disk = ArtifactCache(_directory) if _directory is not None else None
        if self._disk is not None:
            # Hash the executable T tree and the loaded evaluator, including in
            # processes whose checkout was edited after import.
            evaluator = [marshal.dumps(fn.__code__.replace(co_filename=""), 2).hex()
                         for fn in (core.run, core.items, core.pair, core.tree_equal)]
            self._disk_identity = digest([FORMAT, self.identity,
                                          sys.implementation.name, sys.version,
                                          evaluator, core.N, core.TRUE,
                                          storage.dumps(self.program)])
        seed = storage.loads(seed_bytes)
        self.grammar = self._admit("self-grammar", "Grammar",
                                   system.build_request(seed, [grammar], "Grammar"))

    def _admit(self, operation, root, request):
        if self._disk is None:
            return self._run(operation, request)
        key = digest([self._disk_identity, self.limit, operation, storage.dumps(request)])
        hit = self._disk.read(key, root)
        if hit is not None:
            return hit
        machine = self._run(operation, request)
        self._disk.write(key, machine)
        return machine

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
        return self._link(tuple(modules), root, encoding)

    @lru_cache(maxsize=16)
    def _link(self, modules, root, encoding):
        # The reader instance binds bootstrap inputs and the preparation limit.
        return self._admit("build", root,
                           system.build_request(self.grammar, modules, root, encoding))

    def read(self, machine, raw):
        if not isinstance(raw, bytes):
            raise MechanicsError("expected original scenario bytes")
        # The native read operation performs parse and independent replay.
        return self.request("read", machine, native_utf8.transport(raw))


def text_tree(checked, *, leaf_text=False):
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
            fields = [name, core.L(*converted)]
            if leaf_text:
                # Supply the spelling of a leaf without classifying it. Retain the
                # ordered parts so the original checked tree remains recoverable.
                spelling = None
                if all(part[0] == "char" for part in converted):
                    spelling = "".join(part[1][0] for part in converted)
                fields.append(spelling)
            node = core.L(*fields)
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


FORMALISMS = Path(__file__).resolve().parents[1] / "formalisms"
_DEFINITION = {"grammars", "root", "encoding", "translator", "controller"}


def _within(base, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise MechanicsError("expected package-relative path")
    target = (base / name).resolve()
    if not target.is_relative_to(base):
        raise MechanicsError("file outside package")
    return target


@dataclass(frozen=True)
class Formalism:
    """Trusted syntax and semantics, independent of any game source."""
    grammars: tuple
    root: str
    encoding: str
    translator: str
    controller: str
    tree: str
    descriptor: str | None
    position_protocol: str | None = None
    output: str | None = None

    @classmethod
    def open(cls, manifest):
        path = Path(manifest)
        base = path.parent.resolve()
        raw = _within(base, path.name).read_bytes()
        spec = json.loads(raw)
        fields = _DEFINITION | {"tree"}
        if not isinstance(spec, dict) or set(spec) - {"positions", "output"} != fields:
            raise MechanicsError("invalid formalism fields")
        return cls._read(base, spec, digest(raw.hex()))

    @classmethod
    def _read(cls, base, spec, descriptor=None):
        modules = spec["grammars"]
        if not isinstance(modules, list) or not modules:
            raise MechanicsError("expected a nonempty grammar list")
        if not all(isinstance(s, str) and s for s in [*modules, spec["root"]]):
            raise MechanicsError("invalid module or root")
        if spec["encoding"] not in ("plain", "canonical"):
            raise MechanicsError("invalid grammar encoding")
        tree = spec.get("tree", "parts-v1")
        if tree not in ("parts-v1", "leaf-text-v1"):
            raise MechanicsError("invalid tree transport")

        positions = spec.get("positions")
        if "positions" in spec and positions != "position-v1":
            raise MechanicsError("invalid position protocol")
        output = spec.get("output")
        if "output" in spec and output != "network-v1":
            raise MechanicsError("invalid formalism output")

        def read(name):
            return _within(base, name).read_bytes()

        return cls(tuple(map(read, modules)), spec["root"], spec["encoding"],
                   read(spec["translator"]).decode("utf-8"),
                   read(spec["controller"]).decode("utf-8"), tree, descriptor, positions, output)


@dataclass(frozen=True, init=False)
class Package(Formalism):
    scenario: bytes

    def __init__(self, scenario, grammars, root, encoding, translator, controller,
                 *, tree="parts-v1", descriptor=None, position_protocol=None, output=None):
        # Keep the six original positional arguments in their public order.
        super().__init__(grammars, root, encoding, translator, controller, tree, descriptor,
                         position_protocol, output)
        object.__setattr__(self, "scenario", scenario)

    @classmethod
    def open(cls, manifest, *, formalism_root=FORMALISMS):
        path = Path(manifest)
        base = path.resolve().parent
        spec = json.loads(path.read_bytes())
        if not isinstance(spec, dict):
            raise MechanicsError("invalid package fields")
        if set(spec) == {"formalism", "scenario"}:
            name = spec["formalism"]
            if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", name):
                raise MechanicsError("invalid formalism name")
            directory = _within(Path(formalism_root).resolve(), name)
            definition = Formalism.open(directory / "formalism.json")
        elif set(spec) == _DEFINITION | {"scenario"}:
            definition = Formalism._read(base, spec)
        else:
            raise MechanicsError("invalid package fields")
        return cls(**vars(definition), scenario=_within(base, spec["scenario"]).read_bytes())


class Language:
    """An explicitly linked grammar and its trusted Proteus programs."""

    def __init__(self, package, service):
        self.service = service
        self.machine = service.build(package.grammars, package.root, package.encoding)
        self.translator = _select(package.translator, "translate")
        if self.translator[0] != "T":
            raise MechanicsError("expected a T translator")
        self.controller = package.controller
        self.leaf_text = package.tree == "leaf-text-v1"
        self.diagnostics = package.descriptor is not None
        self.position_protocol = package.position_protocol
        self.output = package.output
        inputs = [service.identity, package.root, package.encoding,
                  [m.hex() for m in package.grammars], package.translator]
        if self.diagnostics:
            inputs.extend([package.descriptor, package.tree])
        self.identity = digest(inputs)

    def translate(self, raw):
        """Check and replay one source, then run its T translator exactly once."""
        checked = self.service.read(self.machine, raw)
        try:
            tree = text_tree(checked, leaf_text=self.leaf_text)
            result = relations.execute(self.translator, tree, self.service.limit)
            tag, payload = core.items(result)
        except core.Limit as exc:
            raise Inconclusive("translation exhausted its preparation budget") from exc
        except (ValueError, core.Fault) as exc:
            raise MechanicsError(f"translator fault: {exc}") from exc
        if tag == "reject" and isinstance(payload, str):
            raise MechanicsError(f"translator rejected: {payload}")
        if tag == "reject" and self.output == "network-v1":
            match _decode(core, payload):
                case [str(reason), role, list() as index, key] if isinstance(role, str) or role == []:
                    where = f" in role {role}" if role else ""
                    if index:
                        where += f" clause {len(index)}"
                    detail = json.dumps(key, ensure_ascii=False)
                    raise MechanicsError(f"translator rejected{where}: {reason} ({detail})")
        if tag != "ok":
            raise MechanicsError("invalid translator reply")
        return _decode(core, payload)

    def _bind(self, raw, configuration, *scope):
        return prepare_controller(self.controller, configuration,
                                  limit=self.service.limit, origin=[self.identity, raw.hex(), *scope],
                                  diagnostics=self.diagnostics,
                                  position_protocol=self.position_protocol)

    def prepare(self, raw):
        """Bind one single-engine configuration before play."""
        if self.output is not None:
            raise MechanicsError("expected single-engine formalism")
        return self._bind(raw, self.translate(raw))


def load(manifest, *, formalism_root=FORMALISMS,
         preparation_limit=PREPARATION_LIMIT, limit=1_000_000,
         route=None, capabilities=None, max_calls=32):
    package = Package.open(manifest, formalism_root=formalism_root)
    language = Language(package, reader_service(preparation_limit))
    return Engine(language.prepare(package.scenario), limit=limit, route=route,
                  capabilities=capabilities, max_calls=max_calls)


def _network_parts(payload):
    """Validate all wiring before binding any opaque configuration."""
    if (not isinstance(payload, list) or len(payload) != 4 or payload[0] != "network-v1"
            or not all(isinstance(part, list) for part in payload[1:])):
        raise MechanicsError("invalid network-v1 envelope")
    _, components, channels, automatic = payload
    if not components or any(not isinstance(c, list) or len(c) != 2 for c in components):
        raise MechanicsError("expected network component pairs")
    names = set(strings([name for name, _ in components], "component names"))
    if not names.issuperset(strings(automatic, "automatic components")):
        raise MechanicsError("unknown automatic component")
    routes = set()
    for channel in channels:
        if (not isinstance(channel, list) or len(channel) != 3
                or not all(isinstance(s, str) and s for s in channel)):
            raise MechanicsError("expected channel triples of nonempty strings")
        sender, receiver, topic = channel
        if sender not in names or receiver not in names:
            raise MechanicsError("channel references unknown component")
        routes.add((sender, receiver, topic))
    if len(routes) != len(channels):
        raise MechanicsError("duplicate channel")
    return components, channels, automatic


def load_network(manifest, *, formalism_root=FORMALISMS,
                 preparation_limit=PREPARATION_LIMIT, limit=1_000_000,
                 route=None, capabilities=None, max_calls=32, max_messages=10000):
    """Translate a network package once and specialize its controller per component."""
    package = Package.open(manifest, formalism_root=formalism_root)
    if package.output != "network-v1":
        raise MechanicsError("expected network-v1 formalism")
    language = Language(package, reader_service(preparation_limit))
    components, channels, automatic = _network_parts(language.translate(package.scenario))
    ports = {}
    for name, configuration in components:
        prepared = language._bind(package.scenario, configuration, package.output, name)
        ports[name] = proteus_port(Engine(prepared, limit=limit, route=route,
                                          capabilities=capabilities, max_calls=max_calls))
    return Network(ports, channels, automatic=automatic, max_messages=max_messages)


if __name__ == "__main__":
    raise SystemExit(play(load))
