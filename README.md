# SANGAM · Multimodal logistics digital twin

Stage 2 prototype for the NLDSL DigiTwin Grand Challenge, entry DT26-1444. It simulates import-container evacuation from a JNPA-inspired terminal during a trailer-driver shortage and compares three recovery policies on identical workloads.

- Live demo: <https://sangam-judge-demo.onrender.com/>
- Submission evidence: [public-evidence/jnpa-0c9865346b8a70cb.zip](public-evidence/jnpa-0c9865346b8a70cb.zip)
- Model, method and limits: [docs/architecture.md](docs/architecture.md)
- Stage 2 architecture sheet: [docs/SANGAM-Stage-2-Architecture.pdf](docs/SANGAM-Stage-2-Architecture.pdf)
- Third-party components: [docs/SANGAM-Third-Party-Components.pdf](docs/SANGAM-Third-Party-Components.pdf)
- Hosting notes: [docs/hosted-demo.md](docs/hosted-demo.md)

## Submission results

Ten paired synthetic workloads of 40 containers at each shortage level. Means at hour 24.

| 3 of 6 crews unavailable | Conventional | Independent | Joint |
| --- | ---: | ---: | ---: |
| Containers evacuated | 38.8 | 36.2 | 40.0 |
| Booked pickups served by the end of their window | 12.0% | 56.0% | 76.0% |
| Mean truck wait, all booked trucks (min) | 238 | 275 | 225 |
| Longest truck wait, average of ten workloads (min) | 345 | 891 | 831 |
| Longest truck wait in any one workload (min) | 360 | 990 | 930 |
| Empty travel (km) | 312 | 220 | 303 |

| 4 of 6 crews unavailable | Conventional | Independent | Joint |
| --- | ---: | ---: | ---: |
| Containers evacuated | 36.4 | 34.6 | 38.4 |
| Booked pickups served by the end of their window | 7.3% | 46.7% | 60.3% |
| Mean truck wait, all booked trucks (min) | 337 | 347 | 318 |
| Longest truck wait, average of ten workloads (min) | 468 | 987 | 888 |
| Longest truck wait in any one workload (min) | 480 | 1140 | 930 |
| Empty travel (km) | 276 | 202 | 286 |

Joint planning clears more containers and keeps most bookings on time. The trucks it re-books wait longer than under conventional dispatch.

Served by the end of the window includes service before the booked time. Across the 300 road pickups at each level that is 11 and 7 under joint planning, 47 and 30 under independent optimization, and none under conventional dispatch, which serves from the booked time. The evidence ZIP also holds the no-shortage baseline, the planning-priority sensitivity, the solver ablation and every per-workload row.

Containers, bookings, crews and trains are synthetic. One parameter, mean port-to-CFS travel time, is calibrated to published LDB aggregates.

## Run the demo

Python 3.11 or later and Node.js 22 are needed.

macOS or Linux:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci --prefix web
npm run build --prefix web
.venv/bin/python -m twin.api
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix web
npm.cmd run build --prefix web
.\.venv\Scripts\python.exe -m twin.api
```

Open <http://127.0.0.1:8000>. This mode serves the dashboard, the simulator and the evidence files from one process. It needs no database and no credentials.

## Reproduce the evidence

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m twin.experiment --out out
```

The second command takes a few minutes and writes `out/jnpa-0c9865346b8a70cb/` with `results.json`, `results.csv`, `comparison.html` and `portal-results.md`, plus a matching ZIP. The run ID is a hash of the results without wall-clock timing, so the same outcome gives the same ID.

Every plan is solved to proven optimum with a fixed tie-break, so the result does not depend on the solver's search order. This was verified on Linux x86-64 with the pinned OR-Tools build. It has not been tested on Windows or macOS.

To publish a new run as the submission evidence served by the demo:

```bash
.venv/bin/python -m twin.experiment --publish public-evidence
```

To check the transcribed LDB values against the original PDFs, install `pymupdf` and run `python -m twin.data --verify-sources`.

## Full stack with Spring Boot and PostgreSQL

Set a local `POSTGRES_PASSWORD` in a Git-ignored `.env` file and run `docker compose -p sangam-demo up --build`. Open <http://127.0.0.1:5173>. The Spring gateway forwards simulator requests and stores each comparison result in PostgreSQL. This stack does not serve the evidence files, so the dashboard shows a one-line note in place of the submission panel there.

## Layout

| Path | Contents |
| --- | --- |
| `twin/model.py` | State model, shortage, the three policies, metrics |
| `twin/optimizer.py` | Rolling CP-SAT plan and the fixed tie-break |
| `twin/experiment.py` | Paired study, sensitivity, ablation, evidence bundle |
| `twin/validate.py` | Independent constraint checker |
| `twin/data.py` | LDB reference values and the travel-time fit |
| `twin/api.py` | HTTP API and static files |
| `web/` | React dashboard |
| `backend/` | Spring Boot gateway for the Compose stack |
| `public-evidence/` | Evidence ZIPs, walkthrough video, manifest |

## Earlier run

`public-evidence/jnpa-d186fd99873b956c.zip` is the first Stage 2 run of 15 December 2026. It is superseded. That run tied each container to one crew under conventional dispatch, booked pickups faster than six crews could serve them, and averaged waiting over served trucks only.
