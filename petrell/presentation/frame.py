"""Immutable, perspective-local snapshots and exact transition identities."""
from collections import Counter
from dataclasses import asdict, dataclass
import json
import unicodedata
from petrell.pmr import format_atom, integer_text


def safe_text(value, *, single_line=False):
    """Remove terminal controls, bidi overrides and unpaired surrogates."""
    value = ''.join(c if c == '\n' or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs')
                    else ' ' for c in value)
    return ' '.join(value.split()) if single_line else value.strip()


def terminal_text(value, *, multiline=True):
    """Escape rather than collapse raw symbolic characters, retaining exact terms."""
    return ''.join(c if (multiline and c == '\n') or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp')
                   else json.dumps(c, ensure_ascii=True)[1:-1]
                   for c in value)


@dataclass(frozen=True)
class Fact:
    atom: str
    count: str  # decimal string preserves arbitrary-precision multiplicity


def counted(state):
    return tuple(Fact(atom, integer_text(n)) for atom, n in
                 sorted((format_atom(a), n) for a, n in state.items() if n > 0))


def atoms(values):
    return tuple(sorted(map(format_atom, values)))


@dataclass(frozen=True)
class Option:
    id: int
    rule_index: int
    consumes: tuple
    guards: tuple
    produces: tuple
    symbolic: str
    command: str = None  # optional, outcome-free categorical command

    @classmethod
    def from_transition(cls, number, t):
        return cls(number, t.rule_index, tuple(map(format_atom, t.lhs)),
                   tuple(map(format_atom, t.guards)), tuple(map(format_atom, t.rhs)), str(t))

    def payload(self):
        result = asdict(self)
        del result['symbolic']
        if result['command'] is None:
            del result['command']
        return result


@dataclass(frozen=True)
class Frame:
    component: str
    epoch: int
    kind: str
    state: tuple = ()
    derived: tuple = ()
    added: tuple = ()
    removed: tuple = ()
    derived_added: tuple = ()
    derived_removed: tuple = ()
    applied: tuple = ()
    options: tuple = ()

    def payload(self):
        result = asdict(self)
        result['options'] = [o.payload() for o in self.options]
        result['applied'] = [o.payload() for o in self.applied]
        return result


def make_frame(component, epoch, kind, state=None, derived=(), options=(), *,
               previous=None, previous_derived=(), applied=()):
    state = Counter() if state is None else Counter(state)
    previous = Counter() if previous is None else Counter(previous)
    derived, previous_derived = set(derived), set(previous_derived)
    return Frame(component, epoch, kind, counted(state), atoms(derived),
                 counted(state - previous), counted(previous - state),
                 atoms(derived - previous_derived), atoms(previous_derived - derived),
                 tuple(Option.from_transition(i, t) for i, t in enumerate(applied, 1)),
                 tuple(Option.from_transition(i, t) for i, t in enumerate(options, 1)))


@dataclass(frozen=True)
class Label:
    id: int
    text: str


@dataclass(frozen=True)
class Rendering:
    narrative: str
    options: tuple
    source: str = 'symbolic'
    fallback: bool = False


class SymbolicPresenter:
    def render(self, frame):
        lines = []
        if frame.kind != 'menu':
            lines.append('State:')
            lines.extend(f'{f.count} × {f.atom}' for f in frame.state)
            if not frame.state:
                lines.append('(empty)')
            for name, facts in (('Derived', frame.derived), ('Derived added', frame.derived_added),
                                ('Derived removed', frame.derived_removed)):
                if facts:
                    lines.append(name + ': ' + ', '.join(facts))
            for name, facts in (('Added', frame.added), ('Removed', frame.removed)):
                if facts:
                    lines.append(name + ': ' + ', '.join(f'{f.count} × {f.atom}' for f in facts))
            if frame.applied:
                lines.append('Applied together:')
                lines.extend(o.symbolic for o in frame.applied)
        return Rendering(terminal_text('\n'.join(lines)),
                         tuple(Label(o.id, terminal_text(o.symbolic, multiline=False)) for o in frame.options))
