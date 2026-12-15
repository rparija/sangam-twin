# Hosted SANGAM demo

`deploy/Demo.Dockerfile` bundles the React dashboard and the Python/OR-Tools simulation in one container. It runs the actual shortage, planning, execution and comparison endpoints. The image uses synthetic inputs and the public aggregate reference data. It does not depend on a desktop tunnel, PostgreSQL, or Spring to run the interactive judge demo. The existing Docker Compose setup still covers the full stack.

## Deploy on Render

Connect a team-controlled Git repository and create a Docker Web Service. Use the repository root as the build context, `deploy/Demo.Dockerfile` as the Dockerfile path and `/api/health` as the health-check path. The container respects the provider's `PORT` and requires no application secrets. Use the assigned HTTPS URL. Keep the repository private if the team wants to publish only the running demo. [Render Docker setup](https://render.com/docs/docker)

Render's free service can sleep and takes about a minute to start after inactivity. An always-on plan avoids that wait and is billed. Review the plan in the hosting account before creating the service. [Free service behavior](https://render.com/docs/free) · [Compute plans](https://render.com/docs/compute-plans)

## Verify the public URL

Open the assigned HTTPS URL in a fresh Incognito window. With the default workload of 40 containers and four unavailable crews, start the conventional plan, trigger the shortage, generate and execute recovery, open the 24-hour comparison, and download the CSV. Confirm that its run ID matches the live comparison. Label downloaded demo runs as exploratory and keep them separate from frozen submission run `jnpa-d186fd99873b956c`.

The demo runs one simulation request at a time on each instance. Health and page assets remain available during a solve. If another simulation request is active, wait for it to finish and retry.

## Local container check

```powershell
docker build -f deploy/Demo.Dockerfile -t sangam-judge-demo .
docker run --rm -p 127.0.0.1:8080:8080 -e PORT=8080 sangam-judge-demo
```

Open `http://127.0.0.1:8080/`. If Docker Desktop reports `invalid file request` from a OneDrive checkout, build from a copy in a regular local directory. This checks the deployment image locally. Public HTTPS and signed-out access require the remote deployment URL.
