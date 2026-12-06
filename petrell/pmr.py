"""Finite, function-free parameterized multiset rewriting."""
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
class Document:
    facts: tuple
    rules: tuple


class ParseError(ValueError):
    pass


def parse(source):
    """PMR89 text syntax; errors include a character-based line and column."""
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

    facts, rules = [], []
    while True:
        space()
        if i == len(source):
            return Document(tuple(facts), tuple(rules))
        if take('->'):
            lhs = ()
        else:
            lhs = side()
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


def format_state(state):
    return ''.join((format_atom(a) + '.\n') * state[a]
                   for a in sorted(state, key=format_atom))


def format_document(doc):
    facts = format_state(Counter(doc.facts))
    rules = ''.join(format_rule(r) + '\n' for r in doc.rules)
    return facts + ('\n' if facts and rules else '') + rules


def ground(atom, binding):
    return Atom(atom.name, tuple(binding[t] if isinstance(t, Var) else t for t in atom.args))


@dataclass(frozen=True)
class Transition:
    rule_index: int
    lhs: tuple
    rhs: tuple

    def __str__(self):
        return format_rule(Rule(self.lhs, self.rhs))


def infer(state, rules):
    """Enumerate ground rule instances, respecting repeated resource demands."""
    index = defaultdict(list)
    for atom in sorted(state, key=format_atom):
        if state[atom] > 0:
            index[atom.signature].append(atom)
    for number, rule in enumerate(rules):
        remaining = Counter(state)

        def match(pos, binding):
            if pos == len(rule.lhs):
                yield Transition(number, tuple(ground(a, binding) for a in rule.lhs),
                                 tuple(ground(a, binding) for a in rule.rhs))
                return
            pattern = rule.lhs[pos]
            for fact in index[pattern.signature]:
                if remaining[fact] <= 0:
                    continue
                bound = binding.copy()
                for x, y in zip(pattern.args, fact.args):
                    if isinstance(x, Var):
                        if bound.setdefault(x, y) != y:
                            break
                    elif x != y:
                        break
                else:
                    remaining[fact] -= 1
                    yield from match(pos + 1, bound)
                    remaining[fact] += 1
        yield from match(0, {})


def apply(state, *transitions):
    """Atomic batch; outputs cannot enable another transition in the batch."""
    lhs = Counter(a for t in transitions for a in t.lhs)
    rhs = Counter(a for t in transitions for a in t.rhs)
    if variables(lhs) or variables(rhs) or any(state[a] < n for a, n in lhs.items()):
        raise ValueError('invalid or conflicting transition')
    return (Counter(state) - lhs) + rhs
