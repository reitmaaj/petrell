"""Finite, function-free parameterized multiset rewriting with positive Horn views."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import re
import unicodedata


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Atom:
    name: str
    args: tuple = ()

    @property
    def signature(self):
        return self.name, len(self.args)


def variables(atoms):
    return {v for a in atoms for v in a.args if isinstance(v, Var)}


@dataclass(frozen=True)
class Rule:
    lhs: tuple
    rhs: tuple

    def __post_init__(self):
        if variables(self.rhs) - variables(self.lhs):
            raise ValueError('unbound RHS variable')


@dataclass(frozen=True)
class Horn:
    head: Atom
    body: tuple

    def __post_init__(self):
        if not self.body:
            raise ValueError('empty Horn body; use a fact')
        if variables((self.head,)) - variables(self.body):
            raise ValueError('unbound Horn head variable')


def derived_signatures(clauses):
    return {c.head.signature for c in clauses}


def validate(facts, rules, clauses):
    facts = tuple(facts)
    idb = derived_signatures(clauses)
    if variables(facts):
        raise ValueError('nonground state')
    if any(a.signature in idb for a in facts):
        raise ValueError('derived predicate in authoritative state')
    if any(a.signature in idb for r in rules for a in r.rhs):
        raise ValueError('derived predicate in rewrite output')
    return idb


@dataclass(frozen=True)
class Document:
    facts: tuple
    rules: tuple
    clauses: tuple = ()

    def __post_init__(self):
        validate(self.facts, self.rules, self.clauses)


class ParseError(ValueError):
    pass


def parse(source):
    """PMR89 text syntax extended with positive Horn clauses."""
    i = 0
    decoder = json.JSONDecoder()

    def fail(message):
        line = source.count('\n', 0, i) + 1
        col = i - source.rfind('\n', 0, i)
        raise ParseError(f'{line}:{col}: {message}')

    def space():
        nonlocal i
        while i < len(source) and source[i] in ' \t\r\n':
            i += 1

    def take(token):
        nonlocal i
        space()
        if source.startswith(token, i):
            i += len(token)
            return True
        return False

    def expect(token):
        if not take(token):
            fail(f'expected {token!r}')

    def ident():
        nonlocal i
        space()
        start = i
        if i == len(source) or source[i] == '_' or not source[i].isidentifier():
            fail('expected identifier')
        i += 1
        while i < len(source) and ('a' + source[i]).isidentifier():
            i += 1
        return unicodedata.normalize('NFC', source[start:i])

    def term():
        nonlocal i
        space()
        if source.startswith('"', i):
            try:
                value, end = decoder.raw_decode(source, i)
                value.encode('utf-8')
            except (ValueError, UnicodeError):
                fail('invalid string')
            i = end
            return value
        match = re.match(r'[+-]?[0-9]+', source[i:])
        if match:
            raw = match.group()
            value = 0
            for digit in raw.lstrip('+-'):
                value = value * 10 + ord(digit) - 48
            i += len(raw)
            return -value if raw.startswith('-') else value
        return Var(ident())

    def atom():
        name = ident()
        expect('(')
        args = []
        if not take(')'):
            args.append(term())
            while take(','):
                args.append(term())
            expect(')')
        return Atom(name, tuple(args))

    def side():
        atoms = [atom()]
        while take(','):
            atoms.append(atom())
        return tuple(atoms)

    facts, rules, clauses = [], [], []
    while True:
        space()
        if i == len(source):
            try:
                return Document(tuple(facts), tuple(rules), tuple(clauses))
            except ValueError as exc:
                fail(str(exc))
        if take('->'):
            lhs = ()
        else:
            lhs = side()
            if take(':-'):
                if len(lhs) != 1:
                    fail('expected one Horn head')
                body = side()
                expect('.')
                try:
                    clauses.append(Horn(lhs[0], body))
                except ValueError as exc:
                    fail(str(exc))
                continue
            if not take('->'):
                expect('.')
                if len(lhs) != 1 or variables(lhs):
                    fail('expected one ground fact')
                facts.extend(lhs)
                continue
        if take('.'):
            rhs = ()
        else:
            rhs = side()
            expect('.')
        try:
            rules.append(Rule(lhs, rhs))
        except ValueError as exc:
            fail(str(exc))


def integer_text(n):
    if n == 0:
        return '0'
    sign = '-' if n < 0 else ''
    n = abs(n)
    chunks = []
    while n:
        n, tail = divmod(n, 10**9)
        chunks.append(tail)
    return sign + str(chunks[-1]) + ''.join(f'{c:09d}' for c in reversed(chunks[:-1]))


def format_atom(atom, names=None):
    def term(v):
        if isinstance(v, Var):
            return v.name if names is None else names.setdefault(v, f'V{len(names)}')
        if isinstance(v, str):
            return json.dumps(v, ensure_ascii=False)
        return integer_text(v)
    return atom.name + '(' + ', '.join(map(term, atom.args)) + ')'


def format_rule(rule):
    names = {}
    lhs = ', '.join(format_atom(a, names) for a in rule.lhs)
    rhs = ', '.join(format_atom(a, names) for a in rule.rhs)
    return (lhs + ' ' if lhs else '') + '-> ' + rhs + '.'


def format_horn(clause):
    names = {}
    head = format_atom(clause.head, names)
    return head + ' :- ' + ', '.join(format_atom(a, names) for a in clause.body) + '.'


def format_state(state):
    return ''.join((format_atom(a) + '.\n') * state[a]
                   for a in sorted(state, key=format_atom))


def format_document(doc):
    facts = format_state(Counter(doc.facts))
    clauses = ''.join(format_horn(c) + '\n' for c in doc.clauses)
    rules = ''.join(format_rule(r) + '\n' for r in doc.rules)
    return '\n'.join(part for part in (facts, clauses, rules) if part)


def ground(atom, binding):
    return Atom(atom.name, tuple(binding[t] if isinstance(t, Var) else t for t in atom.args))


def make_index(atoms):
    index = defaultdict(list)
    for atom in sorted(atoms, key=format_atom):
        index[atom.signature].append(atom)
    return index


def bindings(patterns, index, remaining=None, observed=frozenset()):
    """Join set-valued observations and optionally reserve linear resources."""
    def match(pos, binding):
        if pos == len(patterns):
            yield binding
            return
        pattern = patterns[pos]
        linear = remaining is not None and pattern.signature not in observed
        for fact in index[pattern.signature]:
            if linear and remaining[fact] <= 0:
                continue
            bound = binding.copy()
            for x, y in zip(pattern.args, fact.args):
                if isinstance(x, Var):
                    if bound.setdefault(x, y) != y:
                        break
                elif x != y:
                    break
            else:
                if linear:
                    remaining[fact] -= 1
                yield from match(pos + 1, bound)
                if linear:
                    remaining[fact] += 1
    yield from match(0, {})


def closure(state, clauses):
    """Least fixed point of positive Horn clauses; return IDB atoms only."""
    clauses = tuple(clauses)
    base = {a for a, count in state.items() if count > 0}
    validate(base, (), clauses)
    derived = set()
    while clauses:
        index = make_index(base | derived)
        new = {ground(c.head, b) for c in clauses for b in bindings(c.body, index)} - derived
        if not new:
            break
        derived.update(new)
    return frozenset(derived)


@dataclass(frozen=True)
class Transition:
    rule_index: int
    lhs: tuple
    rhs: tuple
    guards: tuple = ()

    def __str__(self):
        return format_rule(Rule(self.lhs + self.guards, self.rhs))


def infer(state, rules, clauses=()):
    """Enumerate ground instances; derived LHS atoms are shared guards."""
    rules, clauses = tuple(rules), tuple(clauses)
    base = {a for a, count in state.items() if count > 0}
    idb = validate(base, rules, clauses)
    index = make_index(base | closure(state, clauses))
    for number, rule in enumerate(rules):
        for binding in bindings(rule.lhs, index, Counter(state), idb):
            lhs = tuple(ground(a, binding) for a in rule.lhs if a.signature not in idb)
            guards = tuple(ground(a, binding) for a in rule.lhs if a.signature in idb)
            rhs = tuple(ground(a, binding) for a in rule.rhs)
            yield Transition(number, lhs, rhs, guards)


def apply(state, *transitions, clauses=()):
    """Atomic batch; every guard and resource is checked in the pre-state."""
    clauses = tuple(clauses)
    lhs = Counter(a for t in transitions for a in t.lhs)
    rhs = Counter(a for t in transitions for a in t.rhs)
    guards = {a for t in transitions for a in t.guards}
    idb = validate((a for a, n in state.items() if n > 0), (), clauses)
    if (variables(lhs) or variables(rhs) or variables(guards)
            or any(a.signature in idb for a in lhs.keys() | rhs.keys())
            or any(state[a] < n for a, n in lhs.items())
            or not guards <= closure(state, clauses)):
        raise ValueError('invalid or conflicting transition')
    return (Counter(state) - lhs) + rhs
