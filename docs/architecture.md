# Architecture, model and method

## Components

| Part | Role | Status |
| --- | --- | --- |
| Python simulator (`twin/model.py`) | Holds the state and advances it in 30-minute steps | Built |
| Rolling planner (`twin/optimizer.py`) | CP-SAT plan over a five-hour look-ahead, remade every step | Built |
| Experiment runner (`twin/experiment.py`) | Paired study, sensitivity, ablation, evidence bundle | Built |
| Independent checker (`twin/validate.py`) | Rebuilds every constraint from executed moves alone | Built |
| HTTP API and dashboard (`twin/api.py`, `web/`) | Scenario steps, comparison, evidence files | Built |
| Spring Boot gateway and PostgreSQL (`backend/`) | Forwards requests and stores comparison results in the Compose stack | Built, local only |
| Event adapters (ULIP, LDB, operator systems) | Normalise external events into the simulator's input contract | Stage 3 |
| Readiness and travel-time forecasting | Predict when each container can move | Stage 3 |

The hosted demo runs the dashboard and the simulator in one container. The simulator accepts an injectable scenario source, which is the entry point for replayed or live events.

## Entities and rules

| Entity | State and rules |
| --- | --- |
| Container | Expected, in yard, ready after clearance, then gate-out or rail departure. Single-tier yard with a dedicated slot each. |
| Booked pickup | Every road container has a booked time and a window of one hour after it. The truck is ready one hour before the booked time. |
| Trailer and driver crew | Six paired crews. A crew is busy for gate service plus the trip. A CFS trip takes 2.5 or 3.5 hours by lane. |
| Gate | Two gate services per 30 minutes. |
| Holding area | Five slots, reserved for the step before planned gate release. |
| Rail | Departures at hours 6, 10, 14, 18 and 22 with four slots. A quarter of the containers are rail-booked for an inland depot. Bookings never exceed a train. |
| Shortage | The chosen number of crews take no new job from hour 2 to hour 13. Trips under way finish. Every policy knows the return time from hour 2. |

Bookings are spread over 20 hours. Forty containers ask for 87.5% of six-crew road capacity, so the day works without a disruption: conventional dispatch evacuates 40 of 40 and serves 99.3% of pickups by the end of their window.

## Policies

All policies share the workload, the shortage and conventional dispatch for the first five hours. They differ from hour 5.

- **Conventional dispatch.** First come, first served from the booked time. The first free crew takes the job. Containers stay on their booked mode.
- **Independent optimization.** The fleet module fixes, for each road job, the crew with the lowest empty distance. The appointment module then optimizes timing around that choice with the same solver and objective. Neither module revises the other.
- **Joint optimization.** Time and crew are chosen together.

Rail-booked containers leave on their booked train under every policy. A rail-booked container may be trucked only after its train has left without it, which does not occur in the Stage 2 workloads.

## Planning model

For every feasible candidate move `m` in the next ten steps, CP-SAT chooses a binary `x[m]`. Each container moves at most once. For every resource and step, `sum(x[m] using it) <= capacity - committed use`. Candidate generation enforces readiness, truck readiness, crew availability and train schedules. Only moves in the current step are committed. The next step plans again.

The value of a move is `BASE + delay cost avoided - empty km`, where the delay cost avoided is the cost of serving the container after the planning window minus the cost of serving it at the chosen step. Delay cost is `MISS` once the booked window is missed, plus `55 x late steps`, plus `AGE x late steps squared`, plus `12 x steps in yard`. `AGE` is set so that a truck six hours late outranks one protected booking. Because the cost of leaving a late truck unserved grows with the square of its lateness, no truck is postponed without limit.

The solver uses one worker, a fixed seed and a deterministic effort limit. A fixed, well-mixed tie-break number is subtracted from each move's value at a scale below one unit of the objective, so equally good plans are separated and the result does not depend on search order. Every plan in the Stage 2 comparison is solved to proven optimum. If the solver returned no solution, the planner would use the same priorities as a feasibility-checked rule.

## Metrics

- **Evacuated** counts gate-outs and rail departures by hour 24.
- **Booked pickups served by the end of their window** is the share of road pickups whose window has closed and whose gate service started no later than the window end. Service before the booked time counts. Across the 300 road pickups at each shortage level that is 11 and 7 under joint planning, 47 and 30 under independent optimization, and none under conventional dispatch, which serves from the booked time. Without early service the joint figures would be 72.3% and 58.0%, and the independent figures 40.3% and 36.7%.
- **Mean truck wait** runs from truck readiness to gate service start over every booked road pickup whose truck was ready before hour 24. An unserved pickup counts up to hour 24. **Longest truck wait** is the largest value in that group for one workload. Study tables give its average over the workloads and the largest value in any one workload.
- **Fixed-cohort yard time** averages yard entry to exit or hour 24 over every workload container.
- **Empty travel** sums the modeled empty depot-to-terminal leg of each road move.
- **Constraint violations** counts planned moves the executor rejected. The independent checker reports breaches separately.

The monthly LDB port-wide dwell covers a different population and window and is not comparable with these metrics.

## Experiment

Each shortage level uses ten seeded workloads of 40 containers. Every policy runs on every workload, so differences are paired. The bundle reports means, sample standard deviations and paired ranges. It also holds:

- the no-shortage conventional baseline;
- a sensitivity table for the joint policy's planning priority (ageing 4 and 8 hours, and a fair-queue setting with no booking protection);
- an ablation that applies the same priorities as a rule without the solver;
- solver status counts and the independent check.

## Parameter provenance

| Parameter | Value | Provenance |
| --- | --- | --- |
| Mean port-to-CFS travel | 3.0 h, lanes of 2.5 h and 3.5 h | CALIBRATED to LDB June and July 2026 (2.8, 3.3 h); checked against August to November (2.9, 3.2, 3.1, 2.9 h) |
| Lane split of 30 minutes either side | 2.5 h and 3.5 h | ASSUMED |
| Step length | 30 minutes | ASSUMED |
| Crews, gates, holding slots | 6, 2 per step, 5 | ASSUMED |
| Rail departures and capacity | Every 4 hours from hour 6, 4 slots | ASSUMED |
| Rail-booked share | 25% | ASSUMED |
| Booking span and pickup window | 20 hours, 1 hour | ASSUMED |
| Shortage window | Hour 2 to hour 13 | ASSUMED, motivated by the May 2026 incident |
| Planning look-ahead | 5 hours | ASSUMED |
| Move value, missed-booking cost, ageing | 100000, 100000, 6 hours | ASSUMED; sensitivity reported |
| Empty leg | 8 or 13 km by depot side | ASSUMED |
| Containers, arrivals, clearance times, bookings | Seeded generator | SYNTHETIC |

## Limits

- One calibrated parameter. Container-level sequences, queues, crew availability and policy effects are not validated against operations.
- Rail carries its booked containers only. Moving CFS cargo to rail, pooling extra crews and pairing export with import trips are not yet levers.
- The yard is single-tier. Rehandling is outside this stage.
- Readiness is given, not forecast.
- The shortage window is known to every policy.

## Integration path

ULIP documents a gateway to LDB, PCS, FOIS and FASTag data. A Stage 3 adapter would normalise identifiers, timestamps, provider and provenance, drop duplicates, and hand events to the simulator's scenario source. Before any operator feed is authorised, a separate emulator plays the physical side so that sync delay and state error can be measured.
