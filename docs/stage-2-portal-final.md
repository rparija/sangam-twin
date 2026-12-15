# SANGAM — JNPA Trailer-Shortage Recovery Digital Twin

Registration `DT26-1444` · Multimodal Logistics · Evidence run `jnpa-d186fd99873b956c`

## Executive summary

SANGAM accelerated container evacuation in both simulated trailer-shortage scenarios. Compared with conventional rules, joint recovery evacuated **13.1% more containers with three crews unavailable** and **11.1% more with four unavailable** by hour 24. Mean modeled truck wait among served road moves fell **16.1% and 19.7%**, respectively. The gains came with **8.3% and 10.8% more total empty travel**. These results describe shortage recovery under the tested model conditions. They do not estimate the impact of deploying SANGAM at JNPA.

## Problem and approach

A trailer shortage limits how many containers can leave the yard, even when cargo is ready for pickup. SANGAM compares conventional rules with independent optimization and joint recovery planning on the same JNPA-inspired synthetic workloads. The recovery planner evaluates road moves against crew and gate availability and tracks missed rail connections. Each severity used ten paired workloads of 40 containers, with seeds 1444–1453. All policies were evaluated at the same 24-hour cutoff.

## Demonstrated results

Each cell shows the mean under **conventional / independent / joint** planning.

| Metric at 24 hours | 3 crews unavailable | 4 crews unavailable |
| --- | ---: | ---: |
| Containers evacuated | 31.20 / 31.30 / 35.30 | 29.80 / 29.10 / 33.10 |
| Completion rate | 78.00% / 78.25% / 88.25% | 74.50% / 72.75% / 82.75% |
| Containers still in backlog | 8.80 / 8.70 / 4.70 | 10.20 / 10.90 / 6.90 |
| Time in yard through cutoff (hours per workload container) | 13.01 / 12.83 / 11.98 | 13.89 / 14.03 / 13.20 |
| Completed-container dwell (hours) | 10.36 / 10.12 / 10.55 | 10.97 / 10.88 / 11.22 |
| Truck wait for served road moves (minutes) | 478.98 / 440.74 / 401.96 | 559.30 / 528.34 / 449.06 |
| Total empty travel (km) | 248.00 / 190.80 / 268.50 | 223.90 / 169.90 / 248.00 |
| Empty km per evacuation | 7.95 / 6.10 / 7.61 | 7.51 / 5.84 / 7.49 |
| Missed rail connections | 2.80 / 2.40 / 2.20 | 2.20 / 2.30 / 2.10 |

Joint recovery evacuated two to five more containers than conventional rules in every paired workload at either severity. It also produced the highest total empty distance at both severities. Empty kilometers per evacuation fell 4.3% and 0.3% against conventional rules, while independent optimization used fewer empty kilometers per evacuation at both severities. The evidence supports prioritizing faster evacuation where that trade-off is acceptable. The paired ranges describe the tested workloads.

## Measurement and calibration limits

The fixed-cohort measure counts yard time for all 40 containers in each workload, from yard entry to exit or hour 24, whichever comes first. That measure fell at both severities even though dwell among completed containers rose. Completed-only dwell uses a different subset under each policy, and the published monthly LDB port-wide dwell covers a different population and observation window.

For executed road moves, modeled truck wait starts at synthetic dispatch readiness, one hour before the original appointment or container arrival, whichever is later. It ends at gate service start. The clock includes remote queuing for a feasible crew and gate slot and excludes gate service, driving time, and unserved requests.

Calibration was limited to aggregate port-to-CFS travel time using June and July data. In one held-out August aggregate check, conventional simulated travel averaged 3.023 and 3.002 hours at the two severities, versus 2.9 hours published. The check does not validate synthetic appointments, fleet and rail decisions, or port-wide dwell.

## Feasibility and solver behavior

All 60 policy executions recorded **zero violations of the constraints implemented in this model**. Joint planning recorded 8 and 28 `fallback: UNKNOWN` ticks at the two severities, respectively. Those ticks used a deterministic, feasibility-checked greedy plan. It also recorded 60 and 54 ticks with no feasible candidates, respectively. Those ticks made no new commitment. The JSON records all solver outcomes and paired results.

## Supporting evidence

Attach only [`jnpa-d186fd99873b956c.zip`](../out/jnpa-d186fd99873b956c.zip). The ZIP contains the matching `results.json`, `results.csv`, `comparison.html`, and `portal-results.md`.
