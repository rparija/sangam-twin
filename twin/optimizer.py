"""Rolling-horizon planning over generated feasible moves."""

from collections import defaultdict

# Deterministic solver effort per plan. Every plan in the Stage 2 study is proved optimal inside it.
SOLVER_BUDGET = 1.0
# Scale that keeps the summed tie-break below one unit of the planning objective.
TIE_BITS = 20
TIE_SCALE = 1 << 26


def rule_order(twin, options):
    return sorted(options, key=lambda m: (-twin.weight(m), m.tick, m.container, m.trailer))


def tie_break(move):
    """A fixed, well-mixed number per move. It separates equally good plans, so the solver has one
    best plan to return whatever its search order or platform."""
    x = (move.container << 12) | (move.tick << 4) | (move.trailer + 1)
    for _ in range(2):
        x = ((x ^ (x >> 16)) * 0x45D9F3B) & 0xFFFFFFFF
    return (x ^ (x >> 16)) & ((1 << TIE_BITS) - 1)


def joint(twin, options):
    feasible_plan = twin.greedy(rule_order(twin, options))

    def fallback(status):
        return feasible_plan, status

    if not options:
        return [], 'no feasible candidates'
    try:
        from ortools.sat.python import cp_model
    except ImportError:
        return fallback('fallback: OR-Tools unavailable')
    model = cp_model.CpModel()
    decisions = [model.new_bool_var(f'm{i}') for i in range(len(options))]
    groups = defaultdict(list)
    capacities = {}
    used = twin.occupied()
    for move, var in zip(options, decisions):
        groups['container', move.container].append(var)
        capacities['container', move.container] = 1
        for key, capacity in twin.resources(move):
            groups[key].append(var)
            capacities[key] = capacity - used[key]
    for key, variables in groups.items():
        model.add(sum(variables) <= capacities[key])
    model.maximize(sum((twin.weight(m) * TIE_SCALE - tie_break(m)) * v for m, v in zip(options, decisions)))
    hint = set(feasible_plan)
    for move, var in zip(options, decisions):
        model.add_hint(var, int(move in hint))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1444
    solver.parameters.max_deterministic_time = SOLVER_BUDGET
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return fallback(f'fallback: {solver.status_name(status)}')
    return [m for m, v in zip(options, decisions) if solver.boolean_value(v)], solver.status_name(status)
