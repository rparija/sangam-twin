"""Deterministic, discrete-time simulation. One tick is 30 minutes."""

from dataclasses import dataclass
from random import Random
from collections import Counter
from statistics import mean
from time import perf_counter

from .data import fit_route_ticks, ingest

MINUTES = 30
YARD_SLOTS = 60
HOLDING_SLOTS = 5
GATES = 2
RAIL_CAPACITY = 4
HORIZON = 48
SHORTAGE_START = 4
RECOVERY_START = 10
WINDOW = 2
CFS_TRANSIT_TICKS = fit_route_ticks(ingest())


@dataclass(frozen=True)
class Container:
    id: int
    arrival: int
    ready: int
    appointment: int
    inbound: int
    cfs: int
    rail_eligible: bool
    rail_due: int


@dataclass(frozen=True)
class Move:
    container: int
    tick: int
    trailer: int = -1
    driver: int = -1

    @property
    def rail(self):
        return self.trailer == -1


def workload(seed, size):
    if not 1 <= size <= YARD_SLOTS:
        raise ValueError(f'Container count must be between 1 and {YARD_SLOTS}')
    rng = Random(seed)
    result = []
    for i in range(size):
        arrival = rng.randrange(7)
        ready = arrival + rng.randrange(1, 5)
        appointment = max(ready, 3 + i // 2)
        result.append(Container(i, arrival, ready, appointment, max(arrival, appointment - 2),
                                rng.randrange(2), i % 4 == 0, 12 if i % 8 == 0 else 20))
    return tuple(result)


class Twin:
    def __init__(self, seed=1444, size=40, severity=4, policy='A', scenario_source=workload):
        if policy not in ('A', 'B', 'C') or not 0 <= severity <= 5:
            raise ValueError('Invalid policy or severity (0–5)')
        self.seed, self.size, self.severity, self.policy = seed, size, severity, policy
        self.containers = scenario_source(seed, size)
        self.tick = 0
        self.executed = {}
        self.history = []
        self.holding = set()
        self.entered = {}
        self.last_plan = []
        self.solver_ms = 0.0
        self.solver_status = 'not run'
        self.solver_calls = Counter()
        self.violations = 0

    def pair_available(self, move, end):
        for t in range(move.tick, end):
            if SHORTAGE_START <= self.tick and SHORTAGE_START <= t < 26 and (move.trailer >= 6 - self.severity or
                                              move.driver >= 6 - self.severity):
                return False
        return True

    def duration(self, move):
        c = self.containers[move.container]
        return 1 if move.rail else (8 if c.rail_eligible else 1 + CFS_TRANSIT_TICKS[c.cfs])

    def requested(self, move):
        return self.containers[move.container].rail_due if move.rail else self.containers[move.container].appointment

    def weight(self, move):
        c = self.containers[move.container]
        tardiness = max(0, move.tick - (c.rail_due if move.rail else c.appointment + WINDOW))
        return 100_000 - 55 * tardiness - 12 * (move.tick - c.arrival) - (0 if move.rail else self.empty_km(move))

    def empty_km(self, move):
        return 8 + 5 * abs(move.trailer % 2 - self.containers[move.container].cfs)

    def static_feasible(self, move):
        c = self.containers[move.container]
        if move.container in self.executed or move.tick < max(self.tick, c.ready, c.arrival + 1):
            return False
        if move.rail:
            # Compatible inland lane and modeled handling agreement are encoded by rail eligibility.
            return c.rail_eligible and move.tick in (12, 20, 28, 36, 44) and move.tick >= c.rail_due and c.ready < move.tick
        end = move.tick + self.duration(move)
        return (move.tick >= c.inbound and end <= HORIZON and self.pair_available(move, end))

    def resources(self, move):
        c = self.containers[move.container]
        t = move.tick
        if move.rail:
            yield ('rail', t), RAIL_CAPACITY
            return
        yield ('gate', t), GATES
        for slot in range(t, t + self.duration(move)):
            yield ('trailer', move.trailer, slot), 1
            yield ('driver', move.driver, slot), 1
        # Queue space is reserved for the tick before release. Unadmitted requests wait remotely.
        if t > max(self.tick, c.inbound):
            yield ('holding', t - 1), HOLDING_SLOTS

    def occupied(self):
        return Counter(key for move in self.executed.values() for key, _ in self.resources(move)
                       if key[-1] >= self.tick)

    def candidates(self):
        result = []
        for c in self.containers:
            if c.id in self.executed:
                continue
            for t in range(max(self.tick, c.ready), min(self.tick + 10, HORIZON)):
                if self.static_feasible(move := Move(c.id, t)):
                    result.append(move)
                for trailer in range(6):
                    # This synthetic fleet models six compatible trailer/driver crews.
                    move = Move(c.id, t, trailer, trailer)
                    if self.static_feasible(move):
                        result.append(move)
        return result

    def greedy(self, options):
        used = self.occupied()
        taken = set()
        selected = []
        for move in options:
            if move.container in taken:
                continue
            resources = tuple(self.resources(move))
            if any(used[key] >= capacity for key, capacity in resources):
                continue
            used.update(key for key, _ in resources)
            taken.add(move.container)
            selected.append(move)
        return selected

    def plan(self):
        from .optimizer import joint

        options = self.candidates()
        if self.policy == 'A':
            # Fixed FCFS appointments and fixed crews. After a missed window retry reactively.
            options = [m for m in options if m.tick >= self.requested(m) and
                       (m.rail or m.trailer == m.container % 6)]
            selected = self.greedy(sorted(options, key=lambda m: (m.tick, m.container, not m.rail)))
            self.solver_status = 'FCFS'
        elif self.policy == 'B':
            # Allocation prefers the CFS-side depot. Scheduling/dispatch then consume these choices.
            # A failed local assignment waits for the next run, with no search across alternatives.
            preferred = {}
            for m in options:
                if not m.rail:
                    c = self.containers[m.container]
                    cost = (self.empty_km(m), abs(m.trailer - (c.id % 6)), m.trailer)
                    preferred[m.container] = min(cost, preferred.get(m.container, cost))
            selected = self.greedy(sorted((m for m in options if m.rail or m.trailer == preferred[m.container][-1]),
                                          key=lambda m: (m.tick != self.requested(m), m.tick, m.container, not m.rail)))
            self.solver_status = 'independent allocation, appointment and dispatch'
        else:
            start = perf_counter()
            selected, self.solver_status = joint(self, options)
            self.solver_ms += (perf_counter() - start) * 1000
            self.solver_calls[self.solver_status] += 1
        self.last_plan = sorted(selected, key=lambda m: (m.tick, m.container))
        return self.last_plan

    def advance(self, selected=None):
        if self.tick >= HORIZON:
            return
        if selected is None:
            selected = self.plan()
        current = [m for m in selected if m.tick == self.tick]
        permitted = self.greedy(m for m in current if self.static_feasible(m))
        self.violations += len(current) - len(permitted)
        for m in permitted:
            self.executed[m.container] = m
        self.holding = {m.container for m in selected if not m.rail and m.tick == self.tick + 1
                        and self.containers[m.container].inbound <= self.tick}
        if len(self.holding) > HOLDING_SLOTS:
            raise RuntimeError('Holding area capacity exceeded')
        self.entered.update({i: self.tick for i in self.holding if i not in self.entered})
        self.tick += 1
        row = {'tick': self.tick, 'backlog': self.metrics()['backlog'], 'holding': len(self.holding),
               'departures': len(permitted)}
        self.history.append(row)

    def metrics(self):
        executed = self.executed
        road = [m for m in executed.values() if not m.rail]
        arrived = [c for c in self.containers if c.arrival < self.tick]
        def avg(values):
            values = list(values)
            return round(mean(values), 2) if values else None

        empty_km = sum(self.empty_km(m) for m in road)
        return {
            'evacuated': len(executed), 'backlog': len(arrived) - len(executed),
            'completion_rate_pct': 100 * len(executed) / self.size,
            'dwell_hours': avg((m.tick + 1 - self.containers[m.container].arrival) / 2 for m in executed.values()),
            'cohort_hours_through_cutoff': sum(
                ((executed[c.id].tick + 1 if c.id in executed else self.tick) - c.arrival) / 2
                for c in arrived
            ) / self.size,
            'truck_wait_minutes': avg((m.tick - self.containers[m.container].inbound) * MINUTES for m in road),
            'truck_turnaround_minutes': avg((m.tick + 1 - self.containers[m.container].inbound) * MINUTES for m in road),
            'port_to_cfs_hours': avg((self.duration(m) - 1) / 2 for m in road
                                     if not self.containers[m.container].rail_eligible),
            'missed_pickups': sum(not c.rail_eligible and c.appointment + WINDOW < self.tick and
                                  (c.id not in executed or executed[c.id].tick > c.appointment + WINDOW) for c in arrived),
            'missed_rail': sum(c.rail_eligible and c.rail_due < self.tick and
                               (c.id not in executed or not executed[c.id].rail or executed[c.id].tick > c.rail_due) for c in arrived),
            'empty_km': empty_km, 'empty_km_per_evacuation': empty_km / len(executed) if executed else None,
            'constraint_violations': self.violations,
            'solver_ms': round(self.solver_ms, 2),
        }
