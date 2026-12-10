"""Independently authored native Lambda rules for subtraction Nim."""
from proteus_bootstrap.core import L
from proteus_bootstrap.extension_demo import data, execute_lambda


def term(tag, *args):
    return L("λ." + tag, *args)


def literal(value):
    return term("lit", ("leaf", value))


def var(name):
    return term("var", name)


def bind(name, value, body):
    return term("app", term("lam", name, body), value)


def values(*terms):
    result = literal(None)
    for value in reversed(terms):
        result = term("pair", value, result)
    return result


def field(record, index=0):
    for _ in range(index):
        record = term("snd", record)
    return term("fst", record)


def call(name, *args):
    return term("app", term("global", name), values(*args))


def branch(left, right, yes, no):
    return term("if", term("eq", left, right), yes, no)


def module():
    # Build a table of [move, successor] rows, then project its move names
    # or look up a proposed move. A wrapped remainder distinguishes a legal
    # move to the empty pile from an impossible removal.
    arg = var("$x")
    pile, units = field(arg), field(arg, 1)
    nil = literal(None)
    drop = branch(units, nil, values(pile),
                  branch(pile, nil, nil,
                         call("drop", term("snd", pile), term("snd", units))))

    config, pile = field(arg), field(arg, 1)
    entry = field(config)
    later = call("options", term("snd", config), pile)
    options = branch(
        config, nil, nil,
        bind("remainder", call("drop", pile, field(entry, 1)),
             branch(var("remainder"), nil, later,
                    term("pair", values(field(entry), field(var("remainder"))), later))),
    )

    table, move = field(arg), field(arg, 1)
    menu = branch(table, nil, nil,
                  term("pair", field(field(table)), call("menu", term("snd", table))))
    successor = field(field(table), 1)
    step = branch(
        table, nil, values(literal("illegal")),
        branch(field(field(table)), move,
               branch(successor, nil, values(literal("win")),
                      values(literal("continue"), successor)),
               call("step", term("snd", table), move)),
    )

    config, request = field(arg), term("snd", arg)
    operation, pile, move = (field(request, i) for i in range(3))
    entry = branch(
        pile, nil, branch(operation, literal("legal"), nil, values(literal("terminal"))),
        bind("table", call("options", config, pile),
             branch(operation, literal("legal"), call("menu", var("table")),
                    call("step", var("table"), move))),
    )
    return term("module", L(("drop", drop), ("options", options), ("menu", menu), ("step", step)),
                entry)


def prepare_lambda(config):
    runner = data("lambda-runner")
    rules = module()
    return lambda request: execute_lambda(runner, rules, (config, request))
