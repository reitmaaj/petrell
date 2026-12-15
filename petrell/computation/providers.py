"""Optional solver providers. Import dependencies only when invoked."""
from .core import Capability, ExecutionStatus as Status, Response, Value
from .linear import Model, OPERATION, REPRESENTATION

LINEAR = Capability(OPERATION, REPRESENTATION, frozenset({"timeout_ms"}))
SMT = Capability("constraint.satisfy/v1", "smtlib2/v1",
                 frozenset({"timeout_ms"}))


class Highs:
    """HiGHS via scipy.optimize.milp; floating-point optimality is solver-reported."""
    def capabilities(self):
        return (LINEAR,)

    def compute(self, request):
        import numpy as np
        from scipy.optimize import Bounds, LinearConstraint, milp
        from scipy.sparse import coo_matrix

        model = Model.from_value(request.payload)
        # Reject integers and worst-case sums beyond exact binary64 range.
        bounds = {n: max(abs(lo), abs(hi)) for n, lo, hi, _ in model.variables}
        cap = 2**53 - 1
        if any(abs(x) > cap for row in model.variables + model.constraints
               for x in row[1:]) or any(abs(c) > cap for _, _, c in model.coefficients):
            raise ValueError("integer outside supported range")
        if sum(abs(cost) * bounds[n] for n, _, _, cost in model.variables) > cap:
            raise ValueError("objective outside supported range")
        for terms in model.rows().values():
            if sum(abs(c) * bounds[n] for n, c in terms) > cap:
                raise ValueError("constraint outside supported range")
        cols = {n: i for i, (n, *_) in enumerate(model.variables)}
        rows = {n: i for i, (n, *_) in enumerate(model.constraints)}
        entries = [(rows[r], cols[c], a) for r, c, a in model.coefficients]
        matrix = coo_matrix(([a for _, _, a in entries],
                             ([r for r, _, _ in entries], [c for _, c, _ in entries])),
                            shape=(len(rows), len(cols)), dtype=float).tocsc()
        # scipy's HiGHS wrapper requires int32 sparse indices on some versions.
        matrix.indices = matrix.indices.astype(np.int32)
        matrix.indptr = matrix.indptr.astype(np.int32)
        constraints = None if not rows else LinearConstraint(
            matrix, [lo for _, lo, _ in model.constraints],
            [hi for _, _, hi in model.constraints])
        options = {"mip_rel_gap": 0.0}
        if request.limits.timeout_ms is not None:
            options["time_limit"] = request.limits.timeout_ms / 1000
        result = milp([c for _, _, _, c in model.variables],
                      integrality=np.ones(len(cols)),
                      bounds=Bounds([lo for _, lo, _, _ in model.variables],
                                    [hi for _, _, hi, _ in model.variables]),
                      constraints=constraints, options=options)
        assignment = None
        if result.x is not None:
            candidate = {n: int(round(float(result.x[i]))) for n, i in cols.items()}
            if all(abs(float(result.x[i]) - candidate[n]) <= 1e-5 for n, i in cols.items()):
                try:
                    model.objective(candidate)
                    assignment = candidate
                except ValueError:
                    pass
        evidence = {"solver": "HiGHS", "status": int(result.status)}
        if result.status == 0 and assignment is not None:
            return model.response(request, Status.COMPLETED, "optimal", assignment, evidence)
        if result.status == 2:
            return model.response(request, Status.COMPLETED, "infeasible", evidence=evidence)
        if result.status == 1:
            # scipy status 1 means iteration/time limit, not necessarily timeout.
            status = Status.TIMEOUT if "time limit" in str(result.message).lower() else Status.COMPLETED
            return model.response(request, status, "feasible" if assignment is not None
                                  else "unknown", assignment, evidence)
        if result.status == 3:
            # Finite variable bounds make true unboundedness impossible.
            return model.response(request, Status.ERROR, None, evidence=evidence)
        return model.response(request, Status.ERROR, None, evidence=evidence)


class CpSat:
    def capabilities(self):
        return (LINEAR,)

    def compute(self, request):
        from ortools.sat.python import cp_model

        model = Model.from_value(request.payload)
        problem = cp_model.CpModel()
        variables = {name: problem.new_int_var(lo, hi, name)
                     for name, lo, hi, _ in model.variables}
        rows = model.rows()
        for name, lo, hi in model.constraints:
            expression = sum(a * variables[v] for v, a in rows[name])
            problem.add_linear_constraint(expression, lo, hi)
        problem.minimize(sum(cost * variables[n] for n, _, _, cost in model.variables))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        if request.limits.timeout_ms is not None:
            solver.parameters.max_time_in_seconds = request.limits.timeout_ms / 1000
        status = solver.solve(problem)
        evidence = {"solver": "CP-SAT", "status": solver.status_name(status)}
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            assignment = {n: solver.value(v) for n, v in variables.items()}
            # FEASIBLE may result from limits or other early termination.
            return model.response(request, Status.COMPLETED,
                                  "optimal" if status == cp_model.OPTIMAL else "feasible",
                                  assignment, evidence)
        if status == cp_model.INFEASIBLE:
            return model.response(request, Status.COMPLETED, "infeasible", evidence=evidence)
        if status == cp_model.UNKNOWN:
            return model.response(request, Status.COMPLETED, "unknown", evidence=evidence)
        return model.response(request, Status.ERROR, None, evidence=evidence)


class Z3:
    def capabilities(self):
        return (LINEAR, SMT)

    def compute(self, request):
        import z3
        if request.operation == SMT.operation:
            payload = request.payload.unpack()
            if set(payload) != {"script"} or type(payload["script"]) is not list:
                raise ValueError("invalid SMT input")
            rows = payload["script"]
            if len(rows) != 1 or len(rows[0]) != 1 or type(rows[0][0]) is not str:
                raise ValueError("expected one SMT-LIB script")
            solver = z3.Solver()
            if request.limits.timeout_ms is not None:
                solver.set(timeout=request.limits.timeout_ms)
            solver.from_string(rows[0][0])
            result = solver.check()
            if result == z3.sat:
                m = solver.model()
                assignments = []
                for d in sorted(m.decls(), key=lambda d: str(d.name())):
                    val = m[d]
                    assignments.append([str(d.name()), val.as_long() if z3.is_int_value(val)
                                        else str(val)])
                return Response(request.id, Status.COMPLETED, "sat",
                                Value.of({"assignments": assignments}))
            if result == z3.unsat:
                return Response(request.id, Status.COMPLETED, "unsat", Value.of({}))
            reason = solver.reason_unknown()
            status = Status.TIMEOUT if "timeout" in reason.lower() else Status.COMPLETED
            return Response(request.id, status, "unknown", Value.of({}),
                            Value.of({"reason": reason}))

        model = Model.from_value(request.payload)
        opt = z3.Optimize()
        if request.limits.timeout_ms is not None:
            opt.set(timeout=request.limits.timeout_ms)
        variables = {n: z3.Int("v_" + str(i)) for i, (n, *_) in enumerate(model.variables)}
        for n, lo, hi, _ in model.variables:
            opt.add(variables[n] >= lo, variables[n] <= hi)
        rows = model.rows()
        for n, lo, hi in model.constraints:
            expr = z3.Sum([a * variables[v] for v, a in rows[n]]) if rows[n] else z3.IntVal(0)
            opt.add(expr >= lo, expr <= hi)
        goal = opt.minimize(z3.Sum([cost * variables[n] for n, _, _, cost in model.variables]))
        status = opt.check()
        if status == z3.unsat:
            return model.response(request, Status.COMPLETED, "infeasible")
        if status == z3.unknown:
            reason = opt.reason_unknown()
            state = Status.TIMEOUT if "timeout" in reason.lower() else Status.COMPLETED
            return model.response(request, state, "unknown", evidence={"reason": reason})
        m = opt.model()
        assignment = {n: m.eval(v, model_completion=True).as_long() for n, v in variables.items()}
        cost = model.objective(assignment)
        lo, hi = goal.lower(), goal.upper()
        optimal = z3.is_int_value(lo) and z3.is_int_value(hi) and lo.as_long() == hi.as_long() == cost
        return model.response(request, Status.COMPLETED, "optimal" if optimal else "feasible",
                              assignment, {"lower": str(lo), "upper": str(hi)})


def standard_registry():
    from .core import Registry
    registry = Registry()
    registry.register("highs", Highs())
    registry.register("cp_sat", CpSat())
    registry.register("z3", Z3())
    return registry
