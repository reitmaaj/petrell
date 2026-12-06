"""Text grammar, Unicode, canonical printing and deterministic parser fuzzing."""
import json
from collections import Counter
from itertools import product
from random import Random
import unittest
import unicodedata

from petrell import (Atom, Document, Horn, ParseError, Rule, Transition, Var,
                     format_atom, format_document, format_horn, format_rule,
                     format_state, parse)
from petrell.pmr import ground, integer_text, variables


class GrammarTests(unittest.TestCase):
    def test_empty_and_whitespace(self):
        for text in ('', ' ', '\t\r\n', '\n' * 200):
            with self.subTest(text=repr(text)):
                self.assertEqual(parse(text), Document((), ()))
                self.assertEqual(format_document(parse(text)), '')

    def test_ground_facts_and_arities(self):
        d = parse('p(). p(1). p("1"). p(1,2). p(1). Q("x").')
        self.assertEqual(d.facts, (Atom('p'), Atom('p', (1,)), Atom('p', ('1',)),
                                  Atom('p', (1, 2)), Atom('p', (1,)), Atom('Q', ('x',))))
        self.assertEqual({a.signature for a in d.facts}, {('p', 0), ('p', 1), ('p', 2), ('Q', 1)})

    def test_whitespace_between_tokens(self):
        text = ' p \t( \n X , -002 ) \r , q(X) \n -> \t out ( X ) . '
        self.assertEqual(parse(text), parse('p(X,-2),q(X)->out(X).'))
        self.assertEqual(parse('h ( X ) :- p ( X ) .'), parse('h(X):-p(X).'))

    def test_empty_sides(self):
        d = parse('-> . -> p(). q() -> .')
        self.assertEqual(d.rules, (Rule((), ()), Rule((), (Atom('p'),)), Rule((Atom('q'),), ())))
        self.assertEqual(format_document(d), '-> .\n-> p().\nq() -> .\n')

    def test_mixed_statement_order(self):
        d = parse('p(1). h(X):-p(X). h(X)->q(X). p(2). q(X)->. k(X):-q(X).')
        self.assertEqual(len(d.facts), 2)
        self.assertEqual([r.rhs for r in d.rules], [(Atom('q', (Var('X'),)),), ()])
        self.assertEqual([c.head.name for c in d.clauses], ['h', 'k'])
        self.assertEqual(format_document(d), 'p(1).\np(2).\n\nh(V0) :- p(V0).\nk(V0) :- q(V0).\n\nh(V0) -> q(V0).\nq(V0) -> .\n')

    def test_identifiers_unicode_normalization(self):
        for name in ('a', 'ABC', 'a_1', 'αβ', '日本語', 'é', 'a\u0301', '𐐀'):
            with self.subTest(name=name):
                self.assertEqual(parse(name + '().').facts, (Atom(unicodedata.normalize('NFC', name)),))
        d = parse('p(e\u0301), q(é) -> r(é).')
        self.assertEqual(variables(d.rules[0].lhs), {Var('é')})
        self.assertEqual(format_rule(d.rules[0]), 'p(V0), q(V0) -> r(V0).')

    def test_strings_are_not_normalized(self):
        d = parse('p("é"). p("e\\u0301").')
        self.assertNotEqual(*d.facts)
        self.assertEqual(d.facts[1].args, ('e\u0301',))

    def test_string_escape_corpus(self):
        for value in ('', '"', '\\', '/', '\b\f\n\r\t', '\x00\x1f', '😀', 'α', 'a,b). -> :-', '\u2028\u2029'):
            for ascii_only in (True, False):
                with self.subTest(value=repr(value), ascii=ascii_only):
                    source = 'p(' + json.dumps(value, ensure_ascii=ascii_only) + ').'
                    d = parse(source)
                    self.assertEqual(d.facts, (Atom('p', (value,)),))
                    self.assertEqual(parse(format_document(d)), d)
        self.assertEqual(parse(r'p("\ud83d\ude00").').facts, (Atom('p', ('😀',)),))

    def test_decimal_normalization(self):
        for literal, expected in (('0', 0), ('-0', 0), ('+0', 0), ('000', 0), ('+0012', 12), ('-0012', -12), ('9223372036854775808', 2**63), ('-9223372036854775809', -2**63-1)):
            with self.subTest(literal=literal):
                d = parse('p(' + literal + ').')
                self.assertEqual(d.facts, (Atom('p', (expected,)),))
                self.assertEqual(format_document(d), f'p({expected}).\n')

    def test_arbitrary_precision_beyond_python_string_limit(self):
        digits = '1234567890' * 501
        for sign in ('', '-'):
            with self.subTest(sign=sign):
                text = 'p(' + sign + digits + ').\n'
                d = parse(text)
                self.assertEqual(format_document(d), text)
                self.assertGreater(abs(d.facts[0].args[0]).bit_length(), 16000)

    def test_integer_formatter_chunk_boundaries(self):
        for exp, delta, sign in product(range(0, 60, 9), (-1, 0, 1), (-1, 1)):
            n = sign * (10**exp + delta)
            with self.subTest(n=n):
                self.assertEqual(integer_text(n), str(n))

    def test_unsupported_grammar(self):
        malformed = (
            'p', 'p(', 'p)', 'p(). .', 'p() q().', 'p(,).', 'p(1,).', 'p(,1).',
            'p(1 2).', 'p(1,,2).', 'p([1]).', 'p({}).', 'p(f(1)).', 'p(1.0).',
            'p(1e3).', 'p(0x10).', 'p(1_000).', 'p(+).', 'p(--1).', 'p(+ 1).',
            'p(١).', 'p(１).', 'p(X).', 'p(true).', 'p(null).', 'p(_X).',
            '1p().', '_p().', 'p-a().', 'a b().', '😀().', '\u0301a().',
            'p(). # comment', 'p(). % comment', 'p(). // comment', '/*x*/p().',
            '\ufeffp().', '\u00a0p().', 'p(\x00).', "p('x').", 'p("x" "y").',
            'p("unterminated).', 'p("x\ny").', 'p("\x00").', 'p("\\x41").',
            'p("\\u00zz").', 'p("\\ud800").', 'p("\\udc00").', 'p("\ud800").',
            'p(),q().', 'p() <- q().', 'p() - > q().', 'p() -> q()', 'p() -> ,q().',
            'p() -> q(),.', 'p() -> q(X).', '-> p(X).', 'p(X)->q(Y).',
            'p(X) :- .', 'p(X),q(X):-r(X).', 'p(X):-q(Y).', 'p(X):-not q(X).',
            'p(X):-q(X),X=1.', 'p(X): -q(X).', 'p():-q(). p().', 'q()->p(). p():-q().',
        )
        for source in malformed:
            with self.subTest(source=repr(source)), self.assertRaisesRegex(ParseError, r'^\d+:\d+: '):
                parse(source)

    def test_diagnostics(self):
        for text, prefix in [('p(', '1:3:'), ('p().\nq(,).', '2:3:'), ('p().\n  !', '2:3:'), ('p("é").\n@', '2:1:')]:
            with self.subTest(text=text), self.assertRaisesRegex(ParseError, '^' + prefix):
                parse(text)


class PrinterTests(unittest.TestCase):
    def test_canonical_sorting_and_multiplicity(self):
        state = Counter({Atom('z'): 2, Atom('a', (2,)): 1, Atom('a', (10,)): 2, Atom('a', ('2',)): 1, Atom('zero'): 0})
        self.assertEqual(format_state(state), 'a("2").\na(10).\na(10).\na(2).\nz().\nz().\n')
        self.assertEqual(Counter(parse(format_state(state)).facts), +state)

    def test_alpha_renaming_across_sides(self):
        a = parse('p(B,A,B),q(C,A)->r(C,B,A).').rules[0]
        b = parse('p(X,Y,X),q(Z,Y)->r(Z,X,Y).').rules[0]
        self.assertEqual(format_rule(a), format_rule(b))
        self.assertEqual(format_rule(a), 'p(V0, V1, V0), q(V2, V1) -> r(V2, V0, V1).')

    def test_horn_head_first_renaming(self):
        c, = parse('h(Y,X):-p(X,Z),q(Z,Y).').clauses
        self.assertEqual(format_horn(c), 'h(V0, V1) :- p(V1, V2), q(V2, V0).')

    def test_variable_names_and_grounding(self):
        a = Atom('p', (Var('A'), 5, Var('A'), Var('B')))
        self.assertEqual(format_atom(a), 'p(A, 5, A, B)')
        names = {Var('B'): 'V0'}
        self.assertEqual(format_atom(a, names), 'p(V1, 5, V1, V0)')
        self.assertEqual(ground(a, {Var('A'): 'x', Var('B'): 2}), Atom('p', ('x', 5, 'x', 2)))
        with self.assertRaises(KeyError):
            ground(a, {Var('A'): 1})

    def test_transition_prints_guards(self):
        t = Transition(1, (Atom('p', (1,)),), (Atom('q'),), (Atom('guard', (1,)),))
        self.assertEqual(str(t), 'p(1), guard(1) -> q().')

    def test_canonicalization_idempotence_generated_documents(self):
        rng = Random(489)
        vals = (0, 1, -3, 10**100, '', 'a\n', 'é', '😀', '"\\')
        for i in range(150):
            fs = tuple(Atom(rng.choice(('a', 'b', 'é')), (rng.choice(vals),)) for _ in range(rng.randrange(20)))
            doc = Document(fs, (Rule((Atom('a', (Var('X'),)),), (Atom('b', (Var('X'),)),)),),
                           (Horn(Atom('h', (Var('Y'),)), (Atom('b', (Var('Y'),)),)),))
            text = format_document(doc)
            with self.subTest(i=i):
                restored = parse(text)
                self.assertEqual(Counter(restored.facts), Counter(fs))
                self.assertEqual(format_document(restored), text)

    def test_bounded_token_fuzz(self):
        rng = Random(891)
        tokens = ['p', 'q', 'X', '(', ')', '.', ',', '->', ':-', '0', '-1', '"x"', ' ', '\n', '!', 'é', '\ud800']
        for _ in range(1200):
            text = ''.join(rng.choices(tokens, k=rng.randrange(1, 40)))
            try:
                doc = parse(text)
            except ParseError:
                continue
            canonical = format_document(doc)
            self.assertEqual(format_document(parse(canonical)), canonical)

    def test_document_constructor_safety(self):
        p = Atom('p', (Var('X'),))
        q = Atom('q', (Var('X'),))
        for ctor in (lambda: Rule((), (p,)), lambda: Horn(p, ()), lambda: Horn(p, (Atom('a'),)),
                     lambda: Document((p,), ()), lambda: Document((Atom('p', (1,)),), (), (Horn(p, (q,)),)),
                     lambda: Document((), (Rule((q,), (p,)),), (Horn(p, (q,)),))):
            with self.assertRaises(ValueError):
                ctor()
        self.assertEqual(Document((Atom('p'),), (), (Horn(p, (q,)),)).facts, (Atom('p'),))
