# SANGAM · JNPA Trailer-Shortage Recovery Digital Twin

Stage 2 prototype for NLDSL DigiTwin Grand Challenge, registration DT26-1444. The simulator replays a representative container evacuation workload under a trailer-driver shortage and compares three recovery policies.

## Start the demo

From the repository in PowerShell, install the pinned Python solver and build the dashboard once:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd ci --prefix web
npm.cmd run build --prefix web
```

Start the local demo with `.\.venv\Scripts\python.exe -m twin.api` and open [the dashboard](http://127.0.0.1:8000). The local mode serves the built React dashboard directly from the simulation service. It needs no database or live credentials.

For Spring Boot and PostgreSQL, set a local `POSTGRES_PASSWORD` in a Git-ignored `.env` file and run `docker compose -p sangam-demo up --build`. Open [the Compose dashboard](http://127.0.0.1:5173). Its Spring API records experiment JSON in PostgreSQL. Simulation phases are reproducible from the scenario inputs, so they can be replayed after a restart.

## Reproduce the evidence

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m twin.experiment --out out --seeds 1444 1445 1446 1447 1448 1449 1450 1451 1452 1453 --severity 3 4
.\.venv\Scripts\python.exe -m twin.data
```

The experiment writes `results.csv`, `results.json`, `comparison.html` and `portal-results.md` under one `out/<run-id>/` directory and a matching ZIP. Submit the four files from one ZIP. IDs include measured outputs, so different execution timing can produce a new ID even when operational outcomes reproduce. The dashboard compares three exploratory seeds and guards its exports with that report's ID. The demo's final joint state uses the displayed seed only.

The reconciled submission evidence is [jnpa-d186fd99873b956c.zip](out/jnpa-d186fd99873b956c.zip). Earlier exports are superseded for submission.

To verify the six transcribed observations against the original public PDFs, install `pymupdf==2.2` into the virtual environment and add `--verify-sources` to the `twin.data` command. The local runtime and normal evidence generation use the checked-in source rows offline.

- [Technical architecture, model and experimental method](docs/architecture.md)
- [Stage 2 portal draft and recording walkthrough](docs/submission.md)
- [Public reference data and provenance](data/jnpa_metrics.csv)
