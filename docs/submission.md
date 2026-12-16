# Stage 2 portal draft · DT26-1444

**Demonstration title** — SANGAM — JNPA Trailer-Shortage Recovery Digital Twin

**Problem and impact.** In May 2026, a shortage of trailer drivers at CFSs delayed evacuation of 25,000 import containers at JNPA, according to the Ministry of Ports, Shipping and Waterways. The response included trailer pooling and rail evacuation. The digital twin lets an operator rehearse those recovery decisions on a representative, synthetic workload. [PIB incident release](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2264338&lang=2&reg=48)

**Solution and innovation.** The model joins trailer-driver availability, truck pickup windows, holding-area releases, terminal readiness and available rail connections in one constrained recovery plan. The scenario runs under conventional rules, independent optimization and joint CP-SAT optimization from the same checkpoint. The prototype uses React, Spring Boot, PostgreSQL and a Python simulator. The public hosted demo runs without a reviewer login. [Open SANGAM on Render](https://sangam-judge-demo.onrender.com/)

**Data and feasibility.** June and July LDB port-to-CFS aggregates were used to set the simulated travel-time parameter. August supplies one aggregate check. Individual consignments, appointments, fleet and rail decisions remain synthetic. Port-wide monthly dwell covers a different population and observation window. [NLDSL analytics reports](https://nldsl.in/our_services.aspx?mpgid=10&pgid1=11&pgidtrail=71)

**Demonstrated results.** Across ten paired seeds per severity, joint recovery increased 24-hour evacuations and lowered fixed-cohort time in the yard and modeled waits for served trucks. Total empty travel increased at both severities. The JSON, CSV, chart and portal results carry the frozen study ID. The backup video shows the exploratory three-seed comparison and its own run IDs. [Frozen run `jnpa-d186fd99873b956c`](https://sangam-judge-demo.onrender.com/evidence/jnpa-d186fd99873b956c.zip) · [Backup walkthrough](https://sangam-judge-demo.onrender.com/evidence/SANGAM-hosted-demo-walkthrough.mp4)

**Stage 3 roadmap.** Add predictive readiness, multi-tier stacks and crane-aware placement, separately assignable tractors, trailers and drivers, more detailed inland handling, and approved external event feeds for the six original SANGAM capabilities.

## 2–3 minute walkthrough

1. **0:00–0:25.** State the May incident and the scale of the representative scenario. Start the 40-container conventional plan using seed 1444 and four unavailable crews.
2. **0:25–0:55.** Trigger the shortage and inspect the backlog, gate appointments and missed pickup counts at hour five.
3. **0:55–1:30.** Generate recovery. Highlight one road appointment with its trailer, driver and holding release, then show a compatible rail booking when available.
4. **1:30–2:05.** Execute recovery and inspect the hour-24 state. Open the submission bundle chart and explain throughput, fixed-cohort time in yard and empty travel at both severities.
5. **2:05–2:30.** Show the matching run ID on the chart and portal results, along with the single August aggregate check. Use portal-permitted formats after checking the team account.

## Delivery checklist

- [x] P0 — Inspect the repository and verify the PIB incident and NLDSL report observations.
- [x] P0 — Run the deterministic scenario, trigger the shortage, execute recovery and test hard constraints.
- [x] P0 — Run paired experiments, calculate calibration error and generate JSON, CSV and the visual comparison.
- [x] P1 — Exercise the React dashboard from start through recovery and export in a browser.
- [x] P1 — Verify Docker Compose startup, Spring-to-Python routing, CSV export through the gateway and PostgreSQL persistence.
- [x] Reconciliation — Eight simulator tests passed. The current dashboard passed a browser check for the fixed-cohort metric and named CSV download. The rebuilt Docker gateway returned an ID-matched CSV, rejected a stale ID and persisted the matching experiment JSON in PostgreSQL. These checks are separate from the simulation evidence bundle.
- [x] P1 — Prepare portal text and a recording walkthrough.
- [ ] Submission — Confirm upload fields and recording formats in the team portal, then submit through the team account.
- [ ] Stage 3 — Extend prediction, yard operations, integration adapters and operating scope.
