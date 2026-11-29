# Setup

## Run it locally with Docker (no keys needed)

```bash
docker compose up --build
```

Open http://localhost:5173. Compose runs Postgres (pgvector), the API (:8000), the worker and the frontend, with **mock providers**: nothing is paid and no key is needed. The API applies `db/schema.sql` on start.

Real providers are paid. Use them only on purpose, with keys in `backend/.env`:

```bash
LLM_PROVIDER=openai MEDIA_PROVIDER=fal docker compose up
```

### Local stack: tips and a paid test

- **Frontend changes:** Vite inside Docker does not see file changes on a Windows bind mount. After editing `frontend/`, run `docker compose restart frontend`.
- **Backend changes:** `docker compose up --build -d` rebuilds the API and worker.
- **Mock pictures and clips:** with `MOCK_PREVIEW=true` (the default) a "generated" picture is your product photo fitted to the frame (marked as a test) and a clip is its picture with a slow push-in, so timing, captions, music and the end card can be judged for free. Tests use plain placeholders.
- **Mock spend and the daily limit:** mock renders are priced like the real models (D14), so a day of local testing can reach the daily limit in the local database. Clear it (local database only) with `docker compose exec -T postgres psql -U postgres -d ugc -c "delete from llm_calls where provider = 'mock'"`.
- **A paid test with the real AI (only with the owner's go and limit):** keys come from `backend/.env`; the access code is off locally.

  ```bash
  LLM_PROVIDER=openai MEDIA_PROVIDER=fal VOICE_PROVIDER=openai docker compose up -d
  ```

  The same variables must be passed again on every `docker compose up`, or the stack falls back to mock. The caps are 5 EUR per ad and 10 EUR per day (D31; add `DAILY_SPEND_LIMIT_EUR=...` for a lower limit on a test day). Real spend so far on the local stack: `docker compose exec -T postgres psql -U postgres -d ugc -c "select round(sum(coalesce(cost_usd, est_cost_usd))*0.91, 3) as eur from llm_calls where status in ('reserved','billed') and provider <> 'mock'"`.
- **Findings archive (D31):** the local worker writes every test ad to `../ugc-archive` next to the repo (`C:\dev\ugc-archive`; set `UGC_ARCHIVE_DIR` for another folder): inputs, storyboard, the exact text each picture and clip got, all outputs, the frames before and after every cut, models, stages, cost and a `notes.md` checklist to fill in. It is outside the repo and never on Cloud Run. To add an older ad, run in the worker: `python -c "from app.worker import build_context; from app.config import get_settings; from app.services.archive import archive_job; print(archive_job(build_context(get_settings()), 'JOB_ID'))"`.

## Run the backend without Docker

Python 3.12 with [uv](https://docs.astral.sh/uv/):

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv -r requirements-dev.txt
cp .env.example .env            # then fill in what you need; never commit .env
.venv/Scripts/python scripts/apply_schema.py      # Windows; .venv/bin/python elsewhere
.venv/Scripts/uvicorn app.main:app --reload --port 8000
.venv/Scripts/python -m app.worker --loop          # second terminal
```

Frontend: `cd frontend && npm install && npm run dev` (reads `VITE_API_BASE_URL`, default `http://localhost:8000`).

The worker and the compose tests need **ffmpeg with libass** on PATH (the Docker image and CI install Debian/Ubuntu's `ffmpeg`; on Windows the gyan.dev "full" build works).

### Music beds

The five 30-second beds in `backend/app/music/` are cut from CC0 tracks (sources and licence: [MUSIC.md](MUSIC.md)). To recut them, download the five tracks from their Free Music Archive pages (free login) into a folder outside the repo and run `.venv/Scripts/python scripts/make_music_beds.py <folder>`. The originals are not committed.

### Voice previews

The four short voice previews in `backend/app/voices/` were made once with `.venv/Scripts/python scripts/make_voice_samples.py` (real voice model, paid: about 0.006 EUR; needs `OPENAI_API_KEY` in `backend/.env`). Run it again only to change the sample line or the voices.

## Tests

```bash
docker run -d --name ugc-test-pg -e POSTGRES_PASSWORD=test -e POSTGRES_DB=ugc_test -p 55432:5432 pgvector/pgvector:pg18
cd backend
TEST_DATABASE_URL=postgresql://postgres:test@localhost:55432/ugc_test .venv/Scripts/python -m pytest
.venv/Scripts/ruff check . && .venv/Scripts/ruff format --check .
```

Tests always run on mock providers with every key blanked and non-local network blocked ([D15](../DECISIONS.md)). Without `TEST_DATABASE_URL` the database tests are skipped locally; in CI they must run.

## Settings

Every setting is listed by name in [backend/.env.example](../backend/.env.example) and [frontend/.env.example](../frontend/.env.example). Money settings are in EUR. Frontend `VITE_` values are public: never put a secret there.

## Database (Neon)

Project `ugc-ad-builder`, AWS Europe Central 1 (Frankfurt), database `neondb`. The API and worker use the pooled URL (`DATABASE_URL`); schema changes use the direct URL (`DATABASE_URL_DIRECT`):

```bash
cd backend && .venv/Scripts/python scripts/apply_schema.py
```

The schema file is idempotent; run it after every change to `db/schema.sql`.

## Deploy (Google Cloud Run + Vercel)

Project `ugc-ad-builder`, region `europe-west4`. No service-account key files: `gcloud auth login` locally, service accounts on Cloud Run ([D16](../DECISIONS.md), [D19](../DECISIONS.md)). These are the commands that were run on 18 Nov 2026.

gcloud is installed per user in `%LOCALAPPDATA%\google-cloud-sdk` (on PATH). If gcloud fails with `NO_CERTIFICATE_OR_CRL_FOUND`, check for a `CURL_CA_BUNDLE` environment variable pointing to an empty file: Python's `requests` uses it as its only CA bundle (one was set to `NUL` on this machine and has been removed).

```bash
gcloud config set project ugc-ad-builder
gcloud config set run/region europe-west4
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com   iamcredentials.googleapis.com storage.googleapis.com iam.googleapis.com

# Image registry; keep only the last 5 images
gcloud artifacts repositories create ugc --repository-format=docker --location=europe-west4
gcloud artifacts repositories set-cleanup-policies ugc --location=europe-west4   --policy=deploy/gcp/ar-cleanup-policy.json --no-dry-run
gcloud auth configure-docker europe-west4-docker.pkg.dev

# Service accounts; each may sign URLs only as itself (IAM signBlob, no key files)
for sa in ugc-api ugc-worker; do
  gcloud iam service-accounts create $sa
  gcloud iam service-accounts add-iam-policy-binding $sa@ugc-ad-builder.iam.gserviceaccount.com     --member=serviceAccount:$sa@ugc-ad-builder.iam.gserviceaccount.com --role=roles/iam.serviceAccountTokenCreator
done

# Private bucket in the EU; jobs/* deleted after 30 days (RETENTION_DAYS)
gcloud storage buckets create gs://ugc-ad-builder-media --location=europe-west4   --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://ugc-ad-builder-media --lifecycle-file=deploy/gcp/bucket-lifecycle.json
for sa in ugc-api ugc-worker; do
  gcloud storage buckets add-iam-policy-binding gs://ugc-ad-builder-media     --member=serviceAccount:$sa@ugc-ad-builder.iam.gserviceaccount.com --role=roles/storage.objectAdmin
done

# Secrets from backend/.env (values piped on stdin, never printed), stored in europe-west4
python backend/scripts/put_secrets.py
# Each service account can read only what it needs:
#   ugc-worker: fal-key, database-url      ugc-api: openai-api-key, database-url, access-codes
gcloud secrets add-iam-policy-binding fal-key   --member=serviceAccount:ugc-worker@ugc-ad-builder.iam.gserviceaccount.com --role=roles/secretmanager.secretAccessor
# (same for the other four pairs)

# Images: the full one (with ffmpeg) for the worker, the slim `api` stage (no ffmpeg, about 480 MB) for the API
TAG=$(git rev-parse --short HEAD)
IMAGE=europe-west4-docker.pkg.dev/ugc-ad-builder/ugc/backend:$TAG
API_IMAGE=europe-west4-docker.pkg.dev/ugc-ad-builder/ugc/api:$TAG
docker build -f backend/Dockerfile -t $IMAGE . && docker push $IMAGE
docker build -f backend/Dockerfile --target api -t $API_IMAGE . && docker push $API_IMAGE

# Worker job: 45-minute task timeout, 1 retry, one task
gcloud run jobs deploy ugc-worker --image=$IMAGE --command=python --args=-m,app.worker   --tasks=1 --parallelism=1 --task-timeout=45m --max-retries=1 --memory=4Gi --cpu=1   --service-account=ugc-worker@ugc-ad-builder.iam.gserviceaccount.com   --env-vars-file=deploy/gcp/worker.env.yaml   --set-secrets=FAL_KEY=fal-key:latest,DATABASE_URL=database-url:latest,OPENAI_API_KEY=openai-api-key:latest,SENTRY_DSN=sentry-dsn:latest

# API service: scales to zero, at most 2 instances; no fal key (it never renders). gen2 and the
# startup CPU boost shorten the wake-up from zero (27 s with the full image on gen1, about 15 s now)
gcloud run deploy ugc-api --image=$API_IMAGE --allow-unauthenticated   --min-instances=0 --max-instances=2 --memory=1Gi --cpu=1 --timeout=300   --execution-environment=gen2 --cpu-boost   --service-account=ugc-api@ugc-ad-builder.iam.gserviceaccount.com   --env-vars-file=deploy/gcp/api.env.yaml   --set-secrets=OPENAI_API_KEY=openai-api-key:latest,DATABASE_URL=database-url:latest,ACCESS_CODES=access-codes:latest,SENTRY_DSN=sentry-dsn:latest,ADMIN_TOKEN=admin-token:latest

# The API may start the worker job, without overrides, and nothing else
gcloud run jobs add-iam-policy-binding ugc-worker   --member=serviceAccount:ugc-api@ugc-ad-builder.iam.gserviceaccount.com --role=roles/run.jobsExecutor
```

Non-secret settings live in `deploy/gcp/api.env.yaml` and `deploy/gcp/worker.env.yaml`. Use those files rather than `--set-env-vars`: on Windows gcloud runs through `cmd`, which eats the `^` in gcloud's custom-delimiter syntax.

A new release: build and push both images with a new tag, then `gcloud run jobs update ugc-worker --image=$IMAGE` and `gcloud run deploy ugc-api --image=$API_IMAGE`. Waking from zero still takes about 15 s (the Python import is about 4 s of it; the rest is Cloud Run starting the container); the site waits and says "Waking up the server" meanwhile. Keeping one instance awake (`--min-instances=1`) would remove the wait for about 10–13 EUR a month.

API: https://ugc-api-1002867777166.europe-west4.run.app (docs at `/docs`).

Frontend: the Vercel project `ugc-creator` (root directory `frontend`, Vite). Settings as of 19 Nov 2026:
- `VITE_API_BASE_URL` = the API URL, set for **Production** and for **Preview on the `v2` branch**. `VITE_` values are baked in at build time: after changing one, redeploy without build cache.
- `VITE_N8N_WEBHOOK_URL` (v1) deleted in all environments.
- Vercel Authentication (deployment protection) is off, so previews are public; generation still needs the access code.
- Production: https://ugc-creator-delta.vercel.app. Stable `v2` preview: https://ugc-creator-git-v2-aimilios-projects-21450502.vercel.app.

Every site that calls the API must be listed in `CORS_ORIGINS` in `deploy/gcp/api.env.yaml` (today: production and the `v2` preview), then applied with `gcloud run services update ugc-api --env-vars-file=deploy/gcp/api.env.yaml` plus the same `--set-secrets` as above.

### M2 deploy (done 28 Nov 2026, each step with the owner's go)

Run on 28 Nov 2026: a local `pg_dump` of Neon first (`C:\dev\backups`, never uploaded), then steps 1–6, image `0a07507`, API revision `ugc-api-00009`. The commands under "Deploy" above now carry the M2 secrets. Kept as the record:

1. Apply the schema to Neon (`scripts/apply_schema.py`): new tables `campaigns`, `brand_kits`, `variants`; new stage, asset and cache kinds (including the `continuity` and `shorten` stages, D30, and the `slots` and `add_scenes` stages, D31); `jobs.phase` (D27); `jobs.pending` (the quick questions waiting for answers, D31). Scene ids, notes, continuity, the start/end notes and the slot filler's structure live in the storyboard JSON (no schema change).
2. The worker now makes the voiceover, so it needs the OpenAI key: grant `ugc-worker` `roles/secretmanager.secretAccessor` on `openai-api-key` and add `OPENAI_API_KEY=openai-api-key:latest` to the job's `--set-secrets` ([D26](../DECISIONS.md)).
3. Set `RENDER_SCENES: "20"` in both `deploy/gcp/*.env.yaml` (the most shots rendered, D32, as in code; the 5 EUR per-ad cap still applies; pinned to 1 until then, [D25](../DECISIONS.md)), build the image (it now installs ffmpeg) and update the job and the service. The new API changes what the live site talks to (pictures, then video), so the M2 frontend goes live with it.
4. Sentry ([details below](#error-reports-sentry)): put the `ugc-api` DSN in Secret Manager as `sentry-dsn` and add `SENTRY_DSN=sentry-dsn:latest` to the `--set-secrets` of the service and the job; set `VITE_SENTRY_DSN` (the `ugc-web` DSN) in Vercel for Production and the `v2` Preview (`vercel env add VITE_SENTRY_DSN production --no-sensitive --yes`, value on stdin; a browser DSN is public by design), then redeploy without build cache.
5. Cleanup ([D34](../DECISIONS.md)): generate the cleanup token (never printed), add it to Secret Manager as `admin-token` (accessor `ugc-api` only) and `ADMIN_TOKEN=admin-token:latest` to the service's `--set-secrets`, and set the same value as the GitHub Actions secret `ADMIN_TOKEN` (`gh secret set ADMIN_TOKEN < file`, then delete the file). After the merge, run the `cleanup` workflow once by hand (Actions tab) and check it answers 200.
6. Paid smoke runs on the live API, with the owner's go and limit: a 3-scene football ad with no photo (1.08 EUR, all 4 shapes) and a second with a voiceover and on-screen text in every scene (see CHANGELOG). Found: Cloud Run answers 411 to a POST with no body, so the cleanup workflow sends `-d ''`.

After the deploy (28 Nov 2026, [D35](../DECISIONS.md)): the API runs the slim image `api:81c5f94` on gen2 with the CPU boost (revision `ugc-api-00012`); the worker job runs `backend:0a07507` with 4 GB (`gcloud run jobs update ugc-worker --region=europe-west4 --memory=4Gi`). The clearer ffmpeg error (PR #7) reaches the worker at its next image update.

### README sample ads (screenshots and video)
The README shows a real ad made on the live site (29 Nov 2026). For another sample:
1. The owner makes the ad on the live site (paid, the owner's go) and saves screenshots in `local-handoff/readme-shots/` (local only): the brief, the story or storyboard (before approving), the price box, the result page, plus the 9:16 video.
2. Crop the empty sides with Pillow (the backend venv has it) into `docs/screenshots/` as JPEG, about 60–150 KB each.
3. Shrink the video under GitHub's 10 MB limit: `ffmpeg -i ad.mp4 -vf scale=720:1280:flags=lanczos -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart ad-readme.mp4`.
4. The owner uploads it through a GitHub comment box (any PR or issue) and **posts the comment**: an upload stays private (404) until then. The bare `https://github.com/user-attachments/assets/...` link on its own line inside `<details>` becomes a player that starts closed.
5. The README goes to `main` through a PR from `v2`. GitHub's rich diff shows the old and new versions together; check the final look at `blob/v2/README.md`.

### Error reports (Sentry)
Sentry organization `aimilios-kamtsis` in the EU region (Frankfurt, `de.sentry.io`), projects `ugc-api` (FastAPI: the API and the worker, tagged `component`) and `ugc-web` (React). Errors only: no tracing, replay or logs, so the free plan is enough.
- Locally: `SENTRY_DSN` in `backend/.env` and `VITE_SENTRY_DSN` in `frontend/.env` (both git-ignored); then `docker compose up -d --build api worker` and `docker compose restart frontend`. The API and worker log `error monitoring on`. Empty = off; tests and CI never set them.
- Privacy: see PRIVACY.md "Error reports". Both projects have `scrubIPAddresses` and `dataScrubber` on and an advanced scrubbing rule that removes `$user.geo.**`; set with the Sentry CLI (`sentry api projects/aimilios-kamtsis/<project>/ -X PUT ...`). A new project needs the same.
- Check it end to end: raise a test error through the app (for example a temporary route called with FastAPI's `TestClient` inside the `api` container, or `setTimeout(() => { throw new Error('Sentry test error') })` in the browser console), then `sentry issue list aimilios-kamtsis/ugc-api --query "Sentry test error" --period 1h`, and resolve the test issue afterwards.
- Still open: readable production stack traces for `ugc-web` need source maps uploaded at build time with a Sentry auth token (a secret: Vercel only, never in the repo).

### Rotate the access code
Never print or commit the code.
1. Generate a new random code and write it as `ACCESS_CODES=` in `backend/.env` (a script, not by hand on screen).
2. `python backend/scripts/put_secrets.py` adds it as a new version of the `access-codes` secret.
3. `gcloud run services update ugc-api --region=europe-west4 --update-secrets=ACCESS_CODES=access-codes:latest --revision-suffix=<new>` so the API reads the new version.
4. Check that `POST /access/check` accepts the new code and refuses the old one, then disable the old version: `gcloud secrets versions disable <old> --secret=access-codes`.

### v1 site
The v1 build stays online at https://ugc-creator-4a20yqpyc-aimilios-projects-21450502.vercel.app (tag `v1-final`; screenshots in `docs/before-after/v1/`).

## GitHub: CI and the ruleset on `main`

CI (`.github/workflows/ci.yml`) runs the jobs `frontend`, `backend` and `docker` on every push and PR, on a pinned `ubuntu-24.04` runner with `actions/checkout@v7`, `actions/setup-python@v7` and `actions/setup-node@v7` ([D23](../DECISIONS.md)). When GitHub announces a new runner image or action major, update them in one commit and check that the run has no annotations.

The ruleset "main protection" (id `27687215`, created 19 Nov 2026 with `gh api`, [D23](../DECISIONS.md)) applies to `refs/heads/main` only:
- force pushes blocked (`non_fast_forward`) and deletion blocked;
- required status checks `frontend`, `backend` and `docker` from GitHub Actions (integration id 15368), and the branch must be up to date before merging (strict);
- no required reviews and an empty bypass list, so it applies to the owner too.

It was created with:
```bash
gh api -X POST repos/Aimilios94/UGC-Creator/rulesets --input ruleset.json
```
where `ruleset.json` holds `name`, `target: branch`, `enforcement: active`, `conditions.ref_name.include: ["refs/heads/main"]`, `bypass_actors: []` and the three rules above. Check it with `gh api repos/Aimilios94/UGC-Creator/rules/branches/main`. A history rewrite on `main` needs the ruleset lifted first (`gh api -X PUT repos/Aimilios94/UGC-Creator/rulesets/27687215 -f enforcement=disabled`), only with the owner's explicit go, and turned back on afterwards.

## Scheduled jobs (from M2)

The cleanup and stale-job sweep run from a GitHub Actions cron every 15 minutes at an odd minute (minutes 7, 22, 37, 52; [D6](../DECISIONS.md), [D34](../DECISIONS.md)): `.github/workflows/cleanup.yml` calls `POST /admin/cleanup` with the `ADMIN_TOKEN` secret. It sweeps stale jobs (`STALE_JOB_MINUTES`, default 55), deletes ads 30 days after their last change (`RETENTION_DAYS`) with their files, and brand kits, logos and campaigns after 30 days without use. Scheduled runs start only from `main`; without the secret the run skips. Locally: `curl -X POST -d "" -H "X-Admin-Token: $ADMIN_TOKEN" localhost:8000/admin/cleanup` (the `-d ""` matters on Cloud Run, which refuses a POST with no body) (the token is in `backend/.env`; read it into the variable, never print it). GitHub disables scheduled workflows in public repositories after 60 days without repository activity; re-enable it in the Actions tab if that happens.
