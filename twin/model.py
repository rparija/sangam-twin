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
CREWS = 6
RAIL_CAPACITY = 4
RAIL_DEPARTURES = (12, 20, 28, 36, 44)
HORIZON = 48
SHORTAGE_START = 4
SHORTAGE_END = 26
RECOVERY_START = 10
WINDOW = 2
LOOKAHEAD = 10
BOOKING_SPAN = 40
# Planning priorities. A move is worth BASE plus the delay cost avoided by making it now instead of
# after the planning window. Missing a booked window costs MISS. Lateness cost grows with the square of
# lateness, so a truck AGEING_HOURS late outranks one protected booking and cannot be postponed forever.
BASE = 100_000
MISS = 100_000
AGEING_HOURS = 6
CFS_TRANSIT_TICKS = fit_route_ticks(ingest())
POLICY_CODES = ('A', 'B', 'C', 'G')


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
    """Seeded synthetic day. Pickups are booked evenly across BOOKING_SPAN ticks, so the default
    40 containers ask for 87.5% of six-crew road capacity. Rail bookings never exceed a train."""
    if not 1 <= size <= YARD_SLOTS:
        raise ValueError(f'Container count must be between 1 and {YARD_SLOTS}')
    rng = Random(seed)
    result = []
    for i in range(size):
        arrival = rng.randrange(7)
        ready = arrival + rng.randrange(1, 5)
        appointment = max(ready, 3 + (i * BOOKING_SPAN) // size)
        result.append(Container(i, arrival, ready, appointment, max(arrival, appointment - 2),
                                rng.randrange(2), i % 4 == 0, RAIL_DEPARTURES[(i // 4) % 4]))
    return tuple(result)


class Twin:
    def __init__(self, seed=1444, size=40, severity=4, policy='A', scenario_source=workload,
                 protect_bookings=True, ageing_hours=AGEING_HOURS):
        if policy not in POLICY_CODES or not 0 <= severity < CREWS:
            raise ValueError(f'Invalid policy or severity (0–{CREWS - 1})')
        self.seed, self.size, self.severity, self.policy = seed, size, severity, policy
        self.miss = MISS if protect_bookings else 0
        self.age = round(BASE / (LOOKAHEAD * (4 * ageing_hours + LOOKAHEAD)))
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
        """Crews at or above the cut are off new assignments from SHORTAGE_START to SHORTAGE_END.
        Moves already under way finish. The shortage is unknown before it starts."""
        if self.tick < SHORTAGE_START:
            return True
        cut = CREWS - self.severity
        if move.trailer < cut and move.driver < cut:
            return True
        return not (move.tick < SHORTAGE_END and end > SHORTAGE_START)

    def duration(self, move):
        c = self.containers[move.container]
        return 1 if move.rail else (8 if c.rail_eligible else 1 + CFS_TRANSIT_TICKS[c.cfs])

    def requested(self, move):
        return self.containers[move.container].rail_due if move.rail else self.containers[move.container].appointment

    def delay_cost(self, c, tick, rail):
        late = max(0, tick - (c.rail_due if rail else c.appointment + WINDOW))
        return self.miss * (late > 0) + 55 * late + self.age * late * late + 12 * (tick - c.arrival)

    def weight(self, move):
        c = self.containers[move.container]
        avoided = self.delay_cost(c, self.tick + LOOKAHEAD, move.rail) - self.delay_cost(c, move.tick, move.rail)
        return BASE + avoided - (0 if move.rail else self.empty_km(move))

    def empty_km(self, move):
        return 8 + 5 * abs(move.trailer % 2 - self.containers[move.container].cfs)

    def static_feasible(self, move):
        c = self.containers[move.container]
        if move.container in self.executed or move.tick < max(self.tick, c.ready, c.arrival + 1):
            return False
        if move.rail:
            # Compatible inland lane and modeled handling agreement are encoded by rail eligibility.
            return c.rail_eligible and move.tick in RAIL_DEPARTURES and move.tick >= c.rail_due and c.ready < move.tick
        if c.rail_eligible and move.tick <= c.rail_due:
            # Rail-booked cargo is trucked only after its booked train has left without it.
            return False
        # A road move may leave the gate at any tick before the cutoff and finish its trip after it.
        return move.tick >= c.inbound and self.pair_available(move, move.tick + self.duration(move))

    def booked_mode(self, move):
        return move.rail == self.containers[move.container].rail_eligible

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
            for t in range(max(self.tick, c.ready), min(self.tick + LOOKAHEAD, HORIZON)):
                if self.static_feasible(move := Move(c.id, t)):
                    result.append(move)
                for trailer in range(CREWS):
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
        from .optimizer import joint, rule_order

        options = self.candidates()
        if self.policy == 'A':
            # Conventional dispatch: booked mode, no service before the booked time, first come
            # first served, and the first free crew takes the job.
            options = [m for m in options if self.booked_mode(m) and m.tick >= self.requested(m)]
            selected = self.greedy(sorted(options, key=lambda m: (m.tick, m.container, m.trailer)))
            self.solver_status = 'FCFS'
        elif self.policy == 'G':
            # Ablation: SANGAM's decision space with the priority rule only, no solver.
            selected = self.greedy(rule_order(self, options))
            self.solver_status = 'priority rule'
        else:
            if self.policy == 'B':
                # Independent modules. The fleet module fixes one crew per road job by lowest empty
                # distance; the appointment module then optimizes timing around that choice. Mode stays
                # as booked. Neither module revises the other.
                preferred = {}
                for m in options:
                    if not m.rail and self.booked_mode(m):
                        c = self.containers[m.container]
                        cost = (self.empty_km(m), abs(m.trailer - (c.id % CREWS)), m.trailer)
                        preferred[m.container] = min(cost, preferred.get(m.container, cost))
                options = [m for m in options if self.booked_mode(m) and
                           (m.rail or m.trailer == preferred[m.container][-1])]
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
        trucks = [c for c in self.containers if not c.rail_eligible]
        waiting = [self.tick - c.inbound for c in trucks if c.id not in self.executed and c.inbound < self.tick]
        row = {'tick': self.tick, 'backlog': self.metrics()['backlog'], 'holding': len(self.holding),
               'departures': len(permitted),
               'on_time': sum(c.id in self.executed and self.executed[c.id].tick <= c.appointment + WINDOW for c in trucks),
               'longest_waiting_minutes': max(waiting, default=0) * MINUTES}
        self.history.append(row)

    def metrics(self):
        executed = self.executed
        road = [m for m in executed.values() if not m.rail]
        arrived = [c for c in self.containers if c.arrival < self.tick]
        # Fixed truck cohort: every road-booked pickup whose truck was ready before the cutoff.
        trucks = [c for c in self.containers if not c.rail_eligible and c.inbound < self.tick]
        closed = [c for c in trucks if c.appointment + WINDOW < self.tick]

        def avg(values):
            values = list(values)
            return round(mean(values), 2) if values else None

        def waited(c):
            return ((executed[c.id].tick if c.id in executed else self.tick) - c.inbound) * MINUTES

        missed = sum(c.id not in executed or executed[c.id].tick > c.appointment + WINDOW for c in closed)
        empty_km = sum(self.empty_km(m) for m in road)
        return {
            'evacuated': len(executed), 'backlog': len(arrived) - len(executed),
            'completion_rate_pct': 100 * len(executed) / self.size,
            'dwell_hours': avg((m.tick + 1 - self.containers[m.container].arrival) / 2 for m in executed.values()),
            'cohort_hours_through_cutoff': sum(
                ((executed[c.id].tick + 1 if c.id in executed else self.tick) - c.arrival) / 2
                for c in arrived
            ) / self.size,
            'truck_wait_cohort_minutes': avg(waited(c) for c in trucks),
            'longest_truck_wait_minutes': max((waited(c) for c in trucks), default=None),
            'truck_wait_minutes': avg((m.tick - self.containers[m.container].inbound) * MINUTES for m in road),
            'truck_turnaround_minutes': avg((m.tick + 1 - self.containers[m.container].inbound) * MINUTES for m in road),
            'port_to_cfs_hours': avg((self.duration(m) - 1) / 2 for m in road
                                     if not self.containers[m.container].rail_eligible),
            'missed_pickups': missed,
            'on_time_pickups_pct': round(100 * (len(closed) - missed) / len(closed), 2) if closed else None,
            'missed_rail': sum(c.rail_eligible and c.rail_due < self.tick and
                               (c.id not in executed or not executed[c.id].rail or executed[c.id].tick > c.rail_due) for c in arrived),
            'empty_km': empty_km, 'empty_km_per_evacuation': empty_km / len(executed) if executed else None,
            'constraint_violations': self.violations,
            'solver_ms': round(self.solver_ms, 2),
        }
