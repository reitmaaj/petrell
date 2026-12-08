"""Lower typed Petrell expressions to general-purpose libcat89 programs.

The finite interpreter owns constants, variable columns, total lookups,
nominal equality, Boolean operations and conditionals. Quantifier planning
and observation scope remain in the host until their native migration.
"""
from cat89.expression import ExpressionProgram, OrdinalBuffer


class NativeExpressions:
    def __init__(self, spec, identities):
        self.spec = spec
        self.identities = identities
        self.types = {name: i for i, name in enumerate(spec.types)}
        self.domains = tuple(spec.size(name) for name in spec.types)
        self.signatures = {
            ("get", f.name): (f.returns, f.args) for f in spec.fields
        }
        self.signatures.update({
            ("get", p.name): (p.distance, (p.family, p.vertex)) for p in spec.paths
        })
        self.signatures.update({
            ("pred", p.name): ("Bool", tuple(t for _, t in p.params))
            for p in spec.predicates
        })
        self.programs = {}

    def compile(self, expr):
        key = self.identities.node(expr)
        if key in self.programs:
            return self.programs[key]
        nodes, operands, leaves, tables = [], [], [], []
        interned, table_ids = {}, {}

        def emit(e):
            identity = self.identities.node(e)
            if identity in interned:
                return interned[identity]
            op = e.op
            argument = 0
            children = ()
            if op == "const":
                argument = e.args[0]
            elif op in ("var", "obs", "exists", "forall"):
                argument = len(leaves)
                leaves.append(e)
                op = "input"
            elif op in ("get", "pred"):
                table = (op, e.args[0])
                if table not in table_ids:
                    table_ids[table] = len(tables)
                    tables.append(table)
                argument = table_ids[table]
                children = tuple(emit(a) for a in e.args[1:])
                op = "lookup"
            else:
                children = tuple(emit(a) for a in e.args)
            first = len(operands)
            operands.extend(children)
            index = len(nodes)
            nodes.append((op, self.types[e.typ], first, len(children), argument))
            interned[identity] = index
            return index

        emit(expr)
        signatures = []
        for table in tables:
            returns, args = self.signatures[table]
            signatures.append((self.types[returns], tuple(self.types[t] for t in args)))
        program = ExpressionProgram(
            self.domains, self.types["Bool"], nodes, operands,
            tuple(self.types[e.typ] for e in leaves), signatures)
        result = program, tuple(leaves), tuple(tables)
        self.programs[key] = result
        return result

    @staticmethod
    def table_buffer(function):
        # The wrapper owns immutable native map values. A reused map
        # can reuse its C buffer without retaining any historical state.
        buffer = getattr(function, "_expression_buffer", None)
        if buffer is None:
            buffer = OrdinalBuffer(function.values())
            function._expression_buffer = buffer
        return buffer

    def evaluate(self, frame, expr, rows, actor):
        program, leaves, tables = self.compile(expr)
        columns = []
        for leaf in leaves:
            if leaf.op == "var":
                columns.append(tuple(row[leaf.args[0]] for row in rows))
            else:
                # The planner handles scope and sparse quantifier joins.
                columns.append(frame.values(leaf, rows, actor))
        evaluator = frame.e
        buffers = tuple(self.table_buffer(
            (evaluator.tables if op == "get" else evaluator.derived)[name][1])
            for op, name in tables)
        return program.evaluate(columns, buffers, len(rows))
