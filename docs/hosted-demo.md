# Hosted SANGAM demo

`deploy/Demo.Dockerfile` bundles the React dashboard, the Python simulator with OR-Tools, and the evidence files in one container. It needs no database, no Spring gateway and no secrets.

## Deploy on Render

Create a Docker Web Service from this repository. Use the repository root as the build context, `deploy/Demo.Dockerfile` as the Dockerfile path and `/api/health` as the health-check path. The container listens on the provider's `PORT`. `render.yaml` holds the same settings. Automatic deploys are off, so each new version is deployed by hand from the Render dashboard.

Render's free plan stops an idle service. The first request after a pause takes about a minute.

## Check a deployment

1. Open the URL in a private browser window. The page shows the submission results at once.
2. Press the four steps in order with seed 1444, 40 containers and 4 of 6 crews unavailable.
3. At hour 24 the page compares the joint plan with conventional dispatch for that workload. It should read 38 against 36 containers evacuated and say that the figures match the submission run.
4. Open the evidence ZIP and the walkthrough video from the links at the top.
5. Run the live comparison. On the free plan it takes one to two minutes.

The service runs one simulation at a time. A second visitor's request waits and retries by itself.

## Local container check

```bash
docker build -f deploy/Demo.Dockerfile -t sangam-judge-demo .
docker run --rm -p 127.0.0.1:8080:8080 -e PORT=8080 sangam-judge-demo
```

Open <http://127.0.0.1:8080/>.
