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

Paste each URL into a separate **Source (URL Link)** field and its text into **Comments**.

| Evidence | Source (URL Link) | Comments |
| --- | --- | --- |
| Live demo | https://sangam-judge-demo.onrender.com/ | Public SANGAM demo verified in Chrome Incognito. Start the conventional plan, trigger the shortage, generate and execute recovery, then compare all three policies at hour 24. The first load may take about a minute. The demo generates exploratory exports. |
| JNPA incident | https://www.pib.gov.in/PressReleasePage.aspx?PRID=2264338&lang=2&reg=48 | Government account of the May 2026 JNPA trailer-driver shortage and recovery measures. The release describes the incident. |
| Calibration source | https://nldsl.in/our_services.aspx?mpgid=10&pgid1=11&pgidtrail=71 | Official NLDSL index for the June–August 2026 LDB reports. June and July port-to-CFS aggregates informed calibration. August provided a single aggregate check. |
| Backup walkthrough | https://sangam-judge-demo.onrender.com/evidence/SANGAM-hosted-demo-walkthrough.mp4 | 53-second Incognito walkthrough showing the shortage, recovery plan, hour-24 results, three-policy comparison, and chart export. The on-screen comparison uses three exploratory seeds, and its run IDs and figures differ from the frozen submission run. |
| Frozen submission evidence | https://sangam-judge-demo.onrender.com/evidence/jnpa-d186fd99873b956c.zip | Frozen run jnpa-d186fd99873b956c. The ZIP includes matching JSON, CSV, a comparison chart, and portal results text for ten paired seeds at each shortage severity. Use this bundle for the submission figures. |

## Copy-ready portal answers

### Solution title

SANGAM — JNPA Trailer-Shortage Recovery Digital Twin

### Problem statement

In May 2026, the Ministry of Ports, Shipping and Waterways reported that a trailer-driver shortage at Jawaharlal Nehru Port Authority (JNPA) delayed evacuation of about 25,000 import containers. SANGAM tests recovery decisions in a representative 40-container simulation using synthetic containers, appointments, crews and rail events. The incident motivates the scenario. The experiment uses its own workload and event history.

Ready cargo can remain in the yard when pickup slots, trailer crews, gate capacity and eligible rail departures fall out of sync. SANGAM compares conventional operating rules, independent optimization and joint recovery planning under identical shortages. It helps operators evaluate how a recovery plan affects container throughput, truck waiting and empty travel before committing to it.

### Expected benefits

The prototype targets faster evacuation and shorter truck waiting through hour 24. The figures below give the conventional baseline and the achieved joint-planning benchmark for each simulated shortage in frozen run jnpa-d186fd99873b956c.

- **Containers evacuated by hour 24.** With three crews unavailable, 31.20 → 35.30 containers per workload (+13.1%). With four unavailable, 29.80 → 33.10 (+11.1%).
- **Mean truck wait for served road moves by hour 24.** With three crews unavailable, 478.98 → 401.96 minutes (−16.1%). With four unavailable, 559.30 → 449.06 minutes (−19.7%).
- **Empty-travel trade-off.** Over the same 24 hours, modeled total empty travel rose from 248.00 to 268.50 km (+8.3%) and from 223.90 to 248.00 km (+10.8%), respectively.

These are means from ten matched synthetic workloads of 40 containers per severity. Each policy uses the same seed, initial workload and shortage severity. Truck wait runs from modeled dispatch readiness to gate service start for served moves. Published LDB data informed aggregate port-to-CFS travel times. Container events, appointments, crews and rail decisions are synthetic.

A future operational pilot would measure a conventional baseline from comparable shortage days using authorized event records. Proposed evaluation targets, subject to agreement with the operator, are a 5-percentage-point gain in the share of planned containers evacuated within 24 hours of a recorded shortage and a 10% reduction in mean dispatch-to-gate waiting minutes for served trucks. Track unserved pickups and total empty kilometers alongside those targets, with empty kilometers per evacuation at or below the measured baseline as a proposed guardrail. Compare episodes with similar demand and shortage severity. These thresholds are proposals for pilot design.

### Innovation & sectoral fit

SANGAM evaluates feasible recovery actions together across pickup timing, crews, gates, holding capacity, and eligible rail departures. The Stage 2 experiment compares this joint plan with conventional rules and independent optimization using matched port-to-CFS workloads. Joint planning cleared more containers at both severities. The independent policy used fewer empty kilometers per evacuation.

### Solution design & architecture

The browser demo runs a Python simulation with CP-SAT recovery planning. It starts with conventional operations, applies the shortage at simulated hour 2, and lets the operator request and execute a recovery plan at hour 5. The run continues through hour 24 and displays all three policies with matching export links. When CP-SAT returns UNKNOWN, the model uses a deterministic, feasibility-checked greedy plan. Live event ingestion, prediction and formal approval are proposed extensions.

### Data & prototype feasibility

The experiment uses synthetic records and ten paired workloads of 40 containers for each shortage severity. June and July public LDB port-to-CFS aggregates informed the travel-time parameter. The single August check compared 2.9 published hours with conventional simulated means of 3.023 and 3.002 hours. The fixed-cohort yard-time measure covers all 40 workload containers through departure or hour 24. All 60 policy executions recorded zero violations of the constraints implemented in the model. Use frozen evidence run jnpa-d186fd99873b956c for the submission figures.
