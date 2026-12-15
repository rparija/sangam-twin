"""Joint rolling horizon planning over generated feasible moves."""

from collections import defaultdict


def joint(twin, options):
    ordered = sorted(options, key=lambda m: (-twin.weight(m), m.tick, m.container, m.trailer))
    feasible_plan = twin.greedy(ordered)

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
    model.maximize(sum(twin.weight(m) * v for m, v in zip(options, decisions)))
    hint = set(feasible_plan)
    for move, var in zip(options, decisions):
        model.add_hint(var, int(move in hint))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 1444
    solver.parameters.max_deterministic_time = 0.08
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return fallback(f'fallback: {solver.status_name(status)}')
    return [m for m, v in zip(options, decisions) if solver.boolean_value(v)], solver.status_name(status)
