"""Independent feasibility check. It rebuilds every modeled constraint from the executed moves alone
and never calls the planner's own feasibility, resource or greedy functions."""

from collections import Counter

from .model import (CFS_TRANSIT_TICKS, CREWS, GATES, HOLDING_SLOTS, HORIZON, RAIL_CAPACITY, RAIL_DEPARTURES,
                    SHORTAGE_END, SHORTAGE_START, WINDOW)


def breaches(twin):
    found = Counter()
    containers = {c.id: c for c in twin.containers}
    gate, rail, trailer_busy, driver_busy = Counter(), Counter(), set(), set()
    cut = CREWS - twin.severity
    for cid, move in twin.executed.items():
        c = containers[cid]
        if cid != move.container:
            found['wrong container key'] += 1
        if not 0 <= move.tick < HORIZON:
            found['outside the 24-hour window'] += 1
        if move.tick < c.ready or move.tick < c.arrival + 1:
            found['moved before ready'] += 1
        if move.trailer == -1:
            rail[move.tick] += 1
            if not c.rail_eligible:
                found['road-only cargo on rail'] += 1
            if move.tick not in RAIL_DEPARTURES:
                found['rail off schedule'] += 1
            if move.tick < c.rail_due:
                found['rail before booked service'] += 1
            if c.ready >= move.tick:
                found['rail without handling margin'] += 1
            continue
        hours = 8 if c.rail_eligible else 1 + CFS_TRANSIT_TICKS[c.cfs]
        gate[move.tick] += 1
        if not (0 <= move.trailer < CREWS and 0 <= move.driver < CREWS):
            found['unknown crew'] += 1
        if move.tick < c.inbound:
            found['served before truck ready'] += 1
        if c.rail_eligible and move.tick <= c.rail_due:
            found['rail-booked cargo trucked before its train left'] += 1
        if move.tick >= SHORTAGE_START and (move.trailer >= cut or move.driver >= cut) and move.tick < SHORTAGE_END:
            found['unavailable crew assigned'] += 1
        for slot in range(move.tick, move.tick + hours):
            if (move.trailer, slot) in trailer_busy:
                found['trailer double-booked'] += 1
            if (move.driver, slot) in driver_busy:
                found['driver double-booked'] += 1
            trailer_busy.add((move.trailer, slot))
            driver_busy.add((move.driver, slot))
    found['gate over capacity'] += sum(count > GATES for count in gate.values())
    found['train over capacity'] += sum(count > RAIL_CAPACITY for count in rail.values())
    found['holding over capacity'] += sum(row['holding'] > HOLDING_SLOTS for row in twin.history)
    return {key: count for key, count in found.items() if count}


def service_timing(twin):
    """Road pickups whose window has closed, by when gate service started. The metrics count service before
    the booked time as served by the end of the window. This shows how many such pickups there are."""
    counts = {'before_booked_time': 0, 'booked_time_to_window_end': 0, 'after_window': 0, 'unserved': 0}
    for c in twin.containers:
        if c.rail_eligible or c.appointment + WINDOW >= twin.tick:
            continue
        move = twin.executed.get(c.id)
        counts['unserved' if move is None else 'before_booked_time' if move.tick < c.appointment else
               'booked_time_to_window_end' if move.tick <= c.appointment + WINDOW else 'after_window'] += 1
    return counts
