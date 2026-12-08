"""Finite nominal types and a typed, data-only categorical specification."""
from dataclasses import dataclass
from math import prod
from types import MappingProxyType
import re


class SpecificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise SpecificationError(message)


def name(value):
    require(type(value) is str and re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", value),
            "invalid identifier: " + repr(value))
    return value


def mapping(value, label):
    require(type(value) is dict, label + " must be an object")
    return value


def sequence(value, label):
    require(type(value) is list, label + " must be an array")
    return value


def keys(value, mandatory, optional=()):
    mapping(value, "declaration")
    require(set(mandatory) <= set(value) <= set(mandatory) | set(optional),
            "invalid declaration keys: " + repr(tuple(value)))


@dataclass(frozen=True)
class Expr:
    op: str
    typ: str
    args: tuple


@dataclass(frozen=True)
class Field:
    name: str
    args: tuple
    returns: str
    initial: tuple
    visibility: str
    mutable: bool
    observe: bool


@dataclass(frozen=True)
class Predicate:
    name: str
    params: tuple
    body: Expr


@dataclass(frozen=True)
class Effect:
    field: str
    at: tuple
    value: Expr


@dataclass(frozen=True)
class Outcome:
    name: str
    when: Expr
    weight: int
    effects: tuple
    reveal: object
    audience: object


@dataclass(frozen=True)
class Rule:
    name: str
    params: tuple
    by: str
    guard: Expr
    outcomes: tuple
    preferences: tuple
    ensures: object = None


@dataclass(frozen=True)
class Refresh:
    field: str
    params: tuple
    when: Expr
    value: Expr


@dataclass(frozen=True)
class PathRanks:
    name: str
    source: str
    target: str
    enabled: str
    seed: str
    family: str
    vertex: str
    distance: str


@dataclass(frozen=True)
class Specification:
    types: object
    fields: tuple
    predicates: tuple
    observations: object
    visible_predicates: tuple
    invariants: object
    rules: tuple
    terminal: Expr
    controller: object
    goals: object
    max_cells: int
    refresh: tuple
    paths: tuple = ()
    search: object = None

    def size(self, typ):
        return len(self.types[typ])

    def encode(self, typ, value):
        values = self.types[typ]
        for i, v in enumerate(values):
            if type(v) is type(value) and v == value:
                return i
        raise SpecificationError("invalid " + typ + " value: " + repr(value))

    def decode(self, typ, index):
        return self.types[typ][index]


class Compiler:
    def __init__(self, raw, max_cells):
        keys(raw, ("types", "fields", "decisions"),
             ("predicates", "observations", "visible_predicates", "invariants", "terminal", "controller", "goals", "refresh", "paths", "search"))
        require(type(max_cells) is int and max_cells > 0, "invalid cell limit")
        self.raw = raw
        self.max_cells = max_cells
        self.types = {"Bool": (False, True)}
        self.fields = {}
        self.signatures = {}
        self.observations = {}
        for typ, values in mapping(raw["types"], "types").items():
            name(typ)
            require(typ != "Bool", "Bool is built in")
            values = sequence(values, typ)
            require(len(values) <= max_cells and all(
                type(v) is str and v for v in values), "invalid domain " + typ)
            require(len(set(values)) == len(values), "duplicate domain value " + typ)
            self.types[typ] = tuple(values)
        require(bool(self.types.get("Agent")), "nonempty Agent type required")
        self.build_fields()
        self.state_fields = tuple(self.fields.values())
        self.paths = self.build_paths()

    def typ(self, value):
        require(type(value) is str and value in self.types,
                "unknown type " + repr(value))
        return value

    def encode(self, typ, value):
        for i, v in enumerate(self.types[typ]):
            if type(v) is type(value) and v == value:
                return i
        raise SpecificationError("invalid " + typ + " value: " + repr(value))

    def cells(self, types):
        n = prod(len(self.types[t]) for t in types)
        require(n <= self.max_cells, "finite table exceeds cell limit")
        return n

    def build_fields(self):
        for field, decl in mapping(self.raw["fields"], "fields").items():
            name(field)
            keys(decl, ("args", "returns", "initial"), ("visibility", "mutable", "observe"))
            args = tuple(self.typ(t) for t in sequence(decl["args"], field))
            returns = self.typ(decl["returns"])
            visibility = decl.get("visibility", "hidden")
            mutable = decl.get("mutable", True)
            require(visibility in ("public", "private", "hidden"),
                    "invalid visibility for " + field)
            require(visibility != "private" or args[:1] == ("Agent",),
                    "private fields need an Agent first argument")
            require(type(mutable) is bool, "mutable must be Boolean")
            observe = decl.get("observe", True)
            require(type(observe) is bool, "observe must be Boolean")
            require(observe or not mutable, "only immutable fields may omit observation")
            values = sequence(decl["initial"], field)
            require(len(values) == self.cells(args), "wrong table size: " + field)
            initial = tuple(self.encode(returns, v) for v in values)
            self.fields[field] = Field(field, args, returns, initial,
                                       visibility, mutable, observe)

    def build_paths(self):
        """Read-only public shortest-path rank functions on finite spans."""
        paths = []
        stored = dict(self.fields)
        for key, decl in mapping(self.raw.get("paths", {}), "paths").items():
            name(key)
            require(key not in self.fields, "path name collides with field " + key)
            keys(decl, ("source", "target", "enabled", "seed", "distance"))
            names = tuple(decl[k] for k in ("source", "target", "enabled", "seed"))
            require(all(type(k) is str and k in stored for k in names),
                    "path inputs must be stored fields")
            source, target, enabled, seed = (stored[k] for k in names)
            require(all(f.visibility == "public" for f in (source, target, enabled, seed)),
                    "path inputs must be public")
            require(not source.mutable and not target.mutable and not seed.mutable,
                    "path endpoints and seeds must be immutable")
            require(len(source.args) == 1 and source.args == target.args == enabled.args
                    and source.returns == target.returns and enabled.returns == "Bool",
                    "incompatible path span")
            require(len(seed.args) == 1 and seed.returns == source.returns,
                    "incompatible path seed function")
            family, vertex = seed.args[0], source.returns
            distance = self.typ(decl["distance"])
            n = len(self.types[vertex])
            require(distance != "Bool" and len(self.types[distance]) == n + 1,
                    "path distance requires |Vertex| finite ranks plus infinity")
            require(self.types[distance] == tuple(str(i) for i in range(n)) + ("unreachable",),
                    "path distance domain must be 0..|Vertex|-1, unreachable")
            self.cells((family, vertex))
            paths.append(PathRanks(key, *names, family, vertex, distance))
            self.fields[key] = Field(key, (family, vertex), distance, (),
                                     "public", False, False)
        return tuple(paths)

    def params(self, raw):
        params = tuple((name(k), self.typ(v)) for k, v in
                       mapping(raw, "parameters").items())
        self.cells(tuple(t for _, t in params))
        return params

    def expect(self, expr, typ):
        require(expr.typ == typ, "expected " + typ + ", got " + expr.typ)
        return expr

    def expr(self, raw, env, *, allow_obs=False):
        require(type(raw) is list and raw and type(raw[0]) is str,
                "expression must be a nonempty operator array")
        op, args = raw[0], raw[1:]
        if op == "var":
            require(len(args) == 1 and type(args[0]) is str and args[0] in env,
                    "unbound variable")
            return Expr(op, env[args[0]], tuple(args))
        if op == "const":
            require(len(args) == 2, "const expects type and value")
            typ = self.typ(args[0])
            return Expr(op, typ, (self.encode(typ, args[1]),))
        if op in ("get", "pred"):
            require(bool(args) and type(args[0]) is str, "missing field/predicate")
            key = args[0]
            if op == "get":
                require(key in self.fields, "unknown field " + key)
                f = self.fields[key]
                types, returns = f.args, f.returns
            else:
                require(key in self.signatures, "unknown predicate " + key)
                types, returns = tuple(t for _, t in self.signatures[key]), "Bool"
            require(len(args) == len(types) + 1, "wrong arity: " + key)
            children = tuple(self.expect(self.expr(a, env, allow_obs=allow_obs), t)
                             for a, t in zip(args[1:], types))
            return Expr(op, returns, (key,) + children)
        if op == "obs":
            require(allow_obs and len(args) == 1 and type(args[0]) is str
                    and args[0] in self.observations, "unknown or unavailable observation")
            return Expr(op, self.observations[args[0]].typ, tuple(args))
        if op == "if":
            require(len(args) == 3, "if expects condition and two branches")
            cond, yes, no = (self.expr(a, env, allow_obs=allow_obs) for a in args)
            self.expect(cond, "Bool")
            self.expect(no, yes.typ)
            return Expr(op, yes.typ, (cond, yes, no))
        if op in ("eq", "and", "or", "not"):
            require((op == "not" and len(args) == 1) or
                    (op == "eq" and len(args) == 2) or
                    (op in ("and", "or") and len(args) >= 1), "wrong operator arity")
            children = tuple(self.expr(a, env, allow_obs=allow_obs) for a in args)
            if op == "eq":
                require(children[0].typ == children[1].typ, "nominal type mismatch")
            else:
                require(all(c.typ == "Bool" for c in children), "Boolean operands required")
            return Expr(op, "Bool", children)
        if op in ("exists", "forall"):
            require(len(args) == 3, "quantifier expects name, type, body")
            var, typ = name(args[0]), self.typ(args[1])
            require(var not in env, "variable shadowing is prohibited")
            body = self.expr(args[2], dict(env, **{var: typ}), allow_obs=allow_obs)
            return Expr(op, "Bool", (var, typ, self.expect(body, "Bool")))
        raise SpecificationError("unknown operator " + op)

    def bool_expr(self, raw, env, *, allow_obs=False):
        return self.expect(self.expr(raw, env, allow_obs=allow_obs), "Bool")

    def build_predicates(self):
        declarations = mapping(self.raw.get("predicates", {}), "predicates")
        for p, decl in declarations.items():
            name(p)
            keys(decl, ("params", "body"))
            self.signatures[p] = self.params(decl["params"])
        predicates = []
        for p, decl in declarations.items():
            params = self.signatures[p]
            body = self.bool_expr(decl["body"], dict(params))
            require(positive(body), "predicate recursion requires positive occurrences: " + p)
            predicates.append(Predicate(p, params, body))
        require(sum(self.cells(tuple(t for _, t in p.params)) for p in predicates)
                <= self.max_cells, "combined predicate table exceeds cell limit")
        return tuple(predicates)

    def build_observations(self):
        for key, raw in mapping(self.raw.get("observations", {}), "observations").items():
            name(key)
            self.observations[key] = self.expr(raw, {"self": "Agent"})

    def build_rule(self, key, decl, public):
        name(key)
        keys(decl, ("params", "by", "outcomes"), ("requires", "preferences", "ensures"))
        params = self.params(decl["params"])
        env = dict(params)
        by = decl["by"]
        require(type(by) is str and env.get(by) == "Agent",
                "decision owner must name an Agent parameter")
        guard = self.bool_expr(decl.get("requires", ["const", "Bool", True]),
                               env, allow_obs=True)
        require(visible(guard, by, self.fields, public),
                "decision guard reads hidden information: " + key)
        outcomes = tuple(self.build_outcome(k, d, env) for k, d in
                         mapping(decl["outcomes"], "outcomes").items())
        require(bool(outcomes), "decision requires at least one outcome")
        preferences = []
        for pref in sequence(decl.get("preferences", []), "preferences"):
            keys(pref, ("when", "weight"))
            condition = self.bool_expr(pref["when"], env, allow_obs=True)
            require(visible(condition, by, self.fields, public),
                    "command preference reads hidden information: " + key)
            weight = pref["weight"]
            require(type(weight) is int and -1000000 <= weight <= 1000000,
                    "preference weight must be a bounded integer")
            preferences.append((condition, weight))
        ensures = None
        if "ensures" in decl:
            ensures = self.bool_expr(decl["ensures"], env)
            require(all(f.visibility == "public" for f in self.state_fields) and
                    visible(ensures, None, self.fields, public),
                    "postcondition requires a public successor state")
        return Rule(key, params, by, guard, outcomes, tuple(preferences), ensures)

    def build_outcome(self, key, decl, env):
        name(key)
        keys(decl, ("effects",), ("when", "weight", "reveal", "audience"))
        when = self.bool_expr(decl.get("when", ["const", "Bool", True]), env)
        weight = decl.get("weight", 1)
        reveal = decl.get("reveal", False)
        require(type(weight) is int and weight > 0, "positive integer weight required")
        require(type(reveal) is bool or reveal == "public",
                "reveal must be Boolean or public")
        audience = None
        if "audience" in decl:
            require(reveal is True and "observer" not in env,
                    "audience requires actor reveal and reserves observer")
            audience = self.bool_expr(decl["audience"], dict(env, observer="Agent"))
        effects = []
        for effect in sequence(decl["effects"], "effects"):
            keys(effect, ("field", "at", "value"))
            field = effect["field"]
            require(type(field) is str and field in self.fields, "unknown effect field")
            f = self.fields[field]
            require(f.mutable, "effect writes immutable field " + field)
            require(field not in self.raw.get("refresh", {}),
                    "effect writes managed refresh field " + field)
            at = sequence(effect["at"], "effect indices")
            require(len(at) == len(f.args), "wrong effect arity")
            indices = tuple(self.expect(self.expr(a, env), t) for a, t in zip(at, f.args))
            value = self.expect(self.expr(effect["value"], env), f.returns)
            effects.append(Effect(field, indices, value))
        return Outcome(key, when, weight, tuple(effects), reveal, audience)

    def build_refresh(self):
        updates = []
        for field, decl in mapping(self.raw.get("refresh", {}), "refresh").items():
            require(field in self.fields and self.fields[field].mutable,
                    "refresh requires a mutable field")
            keys(decl, ("params", "value"), ("when",))
            f = self.fields[field]
            params = self.params(decl["params"])
            require(tuple(t for _, t in params) == f.args, "refresh parameter types mismatch")
            env = dict(params)
            when = self.bool_expr(decl.get("when", ["const", "Bool", True]), env)
            value = self.expect(self.expr(decl["value"], env), f.returns)
            updates.append(Refresh(field, params, when, value))
        return tuple(updates)

    def compile(self):
        predicates = self.build_predicates()
        public = {p.name for p in predicates}
        while True:
            new = {p.name for p in predicates if
                   visible(p.body, None, self.fields, public)}
            if new == public:
                break
            public = new
        self.build_observations()
        exported = tuple(sequence(self.raw.get("visible_predicates", []),
                                  "visible_predicates"))
        require(all(type(k) is str and k in public for k in exported),
                "only public predicates can be exported")
        require(len(set(exported)) == len(exported), "duplicate exported predicate")
        require(not (set(exported) & (set(self.fields) | set(self.observations))),
                "exported predicate name collides with observation or field")
        invariants = {name(k): self.bool_expr(v, {}) for k, v in
                      mapping(self.raw.get("invariants", {}), "invariants").items()}
        terminal = self.bool_expr(self.raw.get("terminal", ["const", "Bool", False]), {})
        require(visible(terminal, None, self.fields, public),
                "terminal condition must be public")
        controller = None
        if "controller" in self.raw:
            controller = self.expect(self.expr(self.raw["controller"], {}), "Agent")
            require(visible(controller, None, self.fields, public),
                    "turn controller must be public")
        goals = {name(k): self.bool_expr(v, {}) for k, v in
                 mapping(self.raw.get("goals", {}), "goals").items()}
        refresh = self.build_refresh()
        rules = tuple(self.build_rule(k, d, public) for k, d in
                      mapping(self.raw["decisions"], "decisions").items())
        search = None
        if "search" in self.raw:
            decl = mapping(self.raw["search"], "search")
            keys(decl, ("max_length", "wins"), ("evaluation", "terminal_no_actions"))
            limit = decl["max_length"]
            require(type(limit) is int and 0 < limit <= 2147483647,
                    "invalid search game-length bound")
            require(controller is not None and len(self.types["Agent"]) == 2,
                    "search requires two players and an explicit controller")
            require(all(f.visibility == "public" for f in self.state_fields),
                    "perfect-information search requires public state fields")
            wins = mapping(decl["wins"], "search wins")
            require(set(wins) == set(self.types["Agent"]),
                    "search requires a win predicate for each agent")
            winners = tuple(self.bool_expr(wins[a], {}) for a in self.types["Agent"])
            features = []
            for item in sequence(decl.get("evaluation", []), "search evaluation"):
                keys(item, ("when", "weight"))
                weight = item["weight"]
                require(type(weight) is int and abs(weight) <= 1000000,
                        "invalid search feature weight")
                features.append((self.bool_expr(item["when"], {}), weight))
            require(all(len(r.outcomes) == 1 for r in rules),
                    "search requires deterministic single-outcome decisions")
            no_actions = decl.get("terminal_no_actions", False)
            require(type(no_actions) is bool, "terminal_no_actions must be Boolean")
            search = (limit, winners, tuple(features), no_actions)
        return Specification(MappingProxyType(dict(self.types)),
                             self.state_fields, predicates,
                             MappingProxyType(dict(self.observations)), exported,
                             MappingProxyType(invariants), rules, terminal,
                             controller, MappingProxyType(goals), self.max_cells, refresh, self.paths, search)


def children(expr):
    return tuple(a for a in expr.args if isinstance(a, Expr))


def positive(expr, polarity=True):
    # A conservative positive fragment: predicate occurrences under equality
    # or negation are excluded from recursive definitions.
    if expr.op == "pred" and not polarity:
        return False
    return all(positive(c, polarity and expr.op not in ("not", "eq", "get", "pred", "if"))
               for c in children(expr))


def visible(expr, actor, fields, public):
    if expr.op == "get":
        f = fields[expr.args[0]]
        if f.visibility != "public":
            if f.visibility != "private" or actor is None or (
                    expr.args[1] != Expr("var", "Agent", (actor,))):
                return False
    if expr.op == "pred" and expr.args[0] not in public:
        return False
    if expr.op == "obs" and actor is None:
        return False
    return all(visible(c, actor, fields, public) for c in children(expr))


def compile_specification(raw, *, max_cells=100000):
    if type(raw) is dict and "modules" in raw:
        from .modules import compose_modules
        keys(raw, ("modules",))
        raw = compose_modules(raw["modules"])
    if type(raw) is dict and "board" in raw:
        from .board import expand_board
        raw = expand_board(raw, max_cells)
    return Compiler(raw, max_cells).compile()
