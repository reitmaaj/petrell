"""Finite, function-free parameterized multiset rewriting with positive Horn views."""
from collections import Counter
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


def validate_identifier(name):
    if (type(name) is not str or not name.isidentifier() or name.startswith('_')
            or unicodedata.normalize('NFC', name) != name):
        raise ValueError('invalid identifier')


def validate_atoms(atoms):
    """Check the Python representation against the text term domain."""
    for atom in atoms:
        if not isinstance(atom, Atom) or not isinstance(atom.args, tuple):
            raise ValueError('invalid atom')
        validate_identifier(atom.name)
        for term in atom.args:
            if isinstance(term, Var):
                validate_identifier(term.name)
            elif type(term) is str:
                try:
                    term.encode('utf-8')
                except UnicodeError as exc:
                    raise ValueError('invalid string') from exc
            elif type(term) is not int:
                raise ValueError('invalid constant')


def validate_program(facts, rules, clauses):
    validate_atoms(facts)
    for rule in rules:
        validate_atoms(rule.lhs)
        validate_atoms(rule.rhs)
    for clause in clauses:
        validate_atoms((clause.head,))
        validate_atoms(clause.body)


def validate_state(state):
    # Check before equality/cache lookups: bools and floats compare equal
    # to integers in Python, but are outside the multiset domain.
    if any(type(n) is not int or n < 0 for n in state.values()):
        raise ValueError('invalid multiset multiplicity')
    validate_atoms(state)
    if variables(state):
        raise ValueError('nonground state')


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
        validate_program(self.facts, self.rules, self.clauses)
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
    validate_state(state)
    return ''.join((format_atom(a) + '.\n') * state[a]
                   for a in sorted(state, key=format_atom))


def format_document(doc):
    facts = format_state(Counter(doc.facts))
    clauses = ''.join(format_horn(c) + '\n' for c in doc.clauses)
    rules = ''.join(format_rule(r) + '\n' for r in doc.rules)
    return '\n'.join(part for part in (facts, clauses, rules) if part)


def ground(atom, binding):
    return Atom(atom.name, tuple(binding[t] if isinstance(t, Var) else t for t in atom.args))


def closure(state, clauses):
    """Least fixed point of positive Horn clauses; return IDB atoms only."""
    from .evaluator import Evaluator
    return Evaluator((), clauses).evaluate(state).derived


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
    from .evaluator import Evaluator
    yield from Evaluator(rules, clauses).evaluate(state)._infer()


def apply(state, *transitions, clauses=()):
    """Atomic batch; every guard and resource is checked in the pre-state."""
    from .evaluator import Evaluator
    return Evaluator((), clauses).evaluate(state).apply(transitions)
