"""Native grounded finite game program. All search callbacks execute in C."""
from ._native import ffi, lib
from .core import check, NotSupported
from .game import SearchResult, has_openspiel


class GameProgram:
    """Own descriptors and the native executable model.

    Expressions are (nodes, operands), with nodes encoded as
    (op, type, first, count, argument). Fields are (type, argument types,
    initial values), actions are (player, guard, writes, ensures).
    The input uses finite ordinal types and ground action IDs.
    """
    def __init__(self, *, domains, bool_type, player_type, fields, actions,
                 max_length, controller, terminal, wins, invariant=None,
                 features=(), terminal_no_actions=False, mutable_fields=None):
        keep = []
        expression_cache = {}

        def alloc(ctype, value):
            ptr = ffi.new(ctype, value)
            keep.append(ptr)
            return ptr

        def array(ctype, values):
            values = list(values)
            return alloc(ctype + "[]", values) if values else ffi.NULL

        def expression(e):
            if e is None:
                return ffi.NULL
            key = id(e)
            if key in expression_cache:
                return expression_cache[key]
            nodes, operands = e
            ns = array("cat89_expr_node", nodes)
            ops = array("size_t", operands)
            ptr = alloc("cat89_game_program_expr *", {
                "nodes": ns, "node_count": len(nodes),
                "operands": ops, "operand_count": len(operands)})
            expression_cache[key] = ptr
            return ptr

        tables = []
        self.lengths = tuple(len(values) for _, _, values in fields)
        self.cells = sum(self.lengths)
        for typ, args, values in fields:
            tables.append({"type": typ, "args": array("size_t", args),
                           "arity": len(args), "values": array("size_t", values),
                           "length": len(values)})
        commands = []
        for player, guard, writes, ensures in actions:
            ws = array("cat89_game_program_write",
                       [(field, cell, expression(value))
                        for field, cell, value in writes])
            commands.append((player, expression(guard), ws, len(writes),
                             expression(ensures)))
        fs = [(expression(cond), weight) for cond, weight in features]
        d = alloc("cat89_game_program_desc *", {
            "domains": array("size_t", domains), "type_count": len(domains),
            "bool_type": bool_type, "player_type": player_type,
            "fields": array("cat89_expr_table", tables), "field_count": len(tables),
            "actions": array("cat89_game_program_action", commands),
            "action_count": len(commands), "max_length": max_length,
            "controller": expression(controller), "terminal": expression(terminal),
            "invariant": expression(invariant),
            "win": [expression(w) for w in wins],
            "features": array("cat89_game_program_feature", fs),
            "feature_count": len(fs), "terminal_no_actions": int(terminal_no_actions),
            "mutable_fields": array("unsigned char", mutable_fields) if mutable_fields is not None else ffi.NULL})
        out = ffi.new("cat89_game_program **")
        check(lib.cat89_game_program_new(d, out))

        def release(ptr, retained=keep):
            lib.cat89_game_program_release(ptr)

        self._ptr = ffi.gc(out[0], release)
        self._game = lib.cat89_game_program_game(self._ptr)

    def _state(self, values, revision):
        values = tuple(values)
        if tuple(len(v) for v in values) != self.lengths:
            raise ValueError("state shape mismatch")
        flat = tuple(x for field in values for x in field)
        arr = ffi.new("size_t[]", flat) if flat else ffi.NULL
        out = ffi.new("cat89_game_state **")
        check(lib.cat89_game_program_state_new(self._ptr, arr, len(flat), revision, out))
        return out[0]

    def _release(self, state):
        self._game.release(self._game.ctx, state)

    def _copy(self, state):
        data = ffi.new("size_t[]", self.cells) if self.cells else ffi.NULL
        rev = ffi.new("size_t *")
        check(lib.cat89_game_program_state_copy(self._ptr, state, data, self.cells, rev))
        offset = 0
        fields = []
        for n in self.lengths:
            fields.append(tuple(ffi.unpack(data + offset, n)) if n else ())
            offset += n
        return tuple(fields), int(rev[0])

    def actions(self, values, revision):
        root = self._state(values, revision)
        try:
            n = ffi.new("size_t *")
            check(lib.cat89_game_actions(self._game, root, ffi.NULL, 0, n))
            count = int(n[0])
            ids = ffi.new("cat89_game_action[]", count) if count else ffi.NULL
            check(lib.cat89_game_actions(self._game, root, ids, count, n))
            if n[0] != count:
                raise RuntimeError("native action count changed")
            return tuple(ffi.unpack(ids, count)) if count else ()
        finally:
            self._release(root)

    def child(self, values, revision, action):
        root = self._state(values, revision)
        out = ffi.new("cat89_game_state **")
        try:
            check(lib.cat89_game_child(self._game, root, action, out))
            try:
                return self._copy(out[0])
            finally:
                self._release(out[0])
        finally:
            self._release(root)

    def search(self, values, revision, *, provider="native", depth=4,
               simulations=256, seed=0):
        providers = {"native": 0, "openspiel": 1, "mcts": 2}
        if provider not in providers:
            raise ValueError("unknown game search provider")
        if provider != "native" and not has_openspiel():
            raise NotSupported("OpenSpiel provider not built")
        root = self._state(values, revision)
        try:
            problem = ffi.new("cat89_game_search_problem *", {
                "game": self._game, "root": root,
                "evaluate": ffi.addressof(lib, "cat89_game_program_evaluate"),
                "evaluate_ctx": self._ptr})
            opts = ffi.new("cat89_game_search_options *", {
                "depth": 0 if provider == "mcts" else depth,
                "simulations": simulations if provider == "mcts" else 0,
                "seed": seed if provider == "mcts" else 0})
            result = ffi.new("cat89_game_search_result *")
            check(lib.petrell_cat89_game_search(problem, providers[provider], opts, result))
            return SearchResult(int(result.action), float(result.value) if result.has_value else None,
                                bool(result.exact), int(result.nodes) if result.has_nodes else None,
                                int(result.simulations) if result.has_simulations else None)
        finally:
            self._release(root)

    def perft(self, values, revision, depth, *, expanded_limit=0):
        root = self._state(values, revision)
        try:
            leaves, expanded = ffi.new("size_t *"), ffi.new("size_t *")
            check(lib.cat89_game_program_perft(self._ptr, root, depth,
                                               expanded_limit, leaves, expanded))
            return int(leaves[0]), int(expanded[0])
        finally:
            self._release(root)
