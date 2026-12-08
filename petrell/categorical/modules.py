"""Compose finite declaration modules without runtime code or file access."""
from copy import deepcopy

from .schema import keys, mapping, name, require, sequence


SECTIONS = ("types", "fields", "predicates", "observations", "invariants",
            "decisions", "goals", "refresh", "paths")
SINGLETONS = ("controller", "terminal", "board", "search")


def compose_modules(modules):
    """Merge disjoint declarations, then check explicit typed imports.

    Imports can refer to any module, including a mutually recursive one.
    Ordinary compilation still checks every expression, visibility rule
    and table. Imports do not bypass the compiler.
    """
    result = {"types": {}, "fields": {}, "decisions": {}}
    exports = {}
    seen = set()
    imports = []
    for module in sequence(modules, "modules"):
        keys(module, ("name", "declarations"), ("requires",))
        ident = name(module["name"])
        require(ident not in seen, "duplicate module " + ident)
        seen.add(ident)
        declarations = mapping(module["declarations"], ident + " declarations")
        keys(declarations, (), SECTIONS + SINGLETONS + ("visible_predicates",))
        for section in SECTIONS:
            if section not in declarations:
                continue
            target = result.setdefault(section, {})
            for key, value in mapping(declarations[section], section).items():
                name(key)
                require(key not in target, "duplicate declaration " + section + "." + key)
                target[key] = deepcopy(value)
                exports[section, key] = ident
        for section in SINGLETONS:
            if section in declarations:
                require(section not in result, "duplicate declaration " + section)
                result[section] = deepcopy(declarations[section])
        if "visible_predicates" in declarations:
            target = result.setdefault("visible_predicates", [])
            for key in sequence(declarations["visible_predicates"], "visible predicates"):
                name(key)
                require(key not in target, "duplicate visible predicate " + key)
                target.append(key)
        imports.append((ident, module.get("requires", {})))
    for ident, required in imports:
        keys(required, (), ("types", "fields", "predicates", "paths"))
        for key in sequence(required.get("paths", []), "required paths"):
            name(key)
            require(exports.get(("paths", key)) not in (None, ident),
                    ident + ": missing imported path " + key)
        for typ in sequence(required.get("types", []), "required types"):
            name(typ)
            require(typ == "Bool" or exports.get(("types", typ)) not in (None, ident),
                    ident + ": missing imported type " + typ)
        for key, signature in mapping(required.get("fields", {}), "required fields").items():
            name(key)
            keys(signature, ("args", "returns"))
            require(exports.get(("fields", key)) not in (None, ident),
                    ident + ": missing imported field " + key)
            declaration = mapping(result["fields"][key], "field declaration")
            require(declaration.get("args") == signature["args"] and
                    declaration.get("returns") == signature["returns"],
                    ident + ": incompatible field import " + key)
        for key, signature in mapping(required.get("predicates", {}), "required predicates").items():
            name(key)
            require(exports.get(("predicates", key)) not in (None, ident),
                    ident + ": missing imported predicate " + key)
            declaration = mapping(result["predicates"][key], "predicate declaration")
            params = mapping(declaration.get("params"), "predicate params")
            require(list(params.values()) == sequence(signature, "predicate signature"),
                    ident + ": incompatible predicate import " + key)
    return result
