# PlacementPilot

PlacementPilot is an evidence-first job-description-to-resume matcher. It compares job requirements with text from a user's uploaded resume and project files, then shows verified evidence quotes, gaps, a deterministic coverage score, saved reports, and skill-demand trends.

## Project status

Stages 0–10: repository, API, authentication, protected evidence ingestion, validated job requirement extraction, evidence-grounded matching, frontend flow, saved match reports, skill-demand analytics, synthetic evaluation, Docker Compose services, CI, and portfolio handoff materials are implemented.

## Planned architecture

- **Frontend:** Next.js, React, TypeScript
- **Backend:** Python, FastAPI, Pydantic
- **Database:** PostgreSQL with pgvector
- **LLM integration:** provider-swappable client selected through environment configuration
- **Quality:** pytest, deterministic scoring, quote verification, and a labelled evaluation set
- **Delivery:** Docker Compose for local containers and GitHub Actions for backend/frontend checks

## Start the local database

1. Copy `.env.example` to `.env` if you want to customize the local database settings.
2. Run `docker compose up -d db`.
3. Check readiness with `docker compose ps`.

The database is for local development. Do not use the example credentials for a public deployment.

Authentication uses Argon2 password hashes and 30-minute JWT access tokens. Before testing login locally, set `JWT_SECRET_KEY` in the root `.env` to a random value generated with `openssl rand -hex 32`. Health and authenticated-user lookups are limited to 120 requests per minute per IP; registration and login are limited to 5 per minute per IP. The default in-memory limiter is for local/single-process use; a multi-instance deployment needs shared storage such as Redis.

The auth API accepts JSON credentials at `POST /auth/register` and `POST /auth/login`. Login returns a bearer access token. Send it as `Authorization: Bearer <token>` to the protected `GET /auth/me` endpoint. Passwords must be 8–128 characters; the API returns the same login error for an unknown email and an incorrect password.

## Upload evidence (Stage 3)

The protected `POST /evidence` endpoint accepts `.txt` and `.md` multipart uploads up to 1 MB. It preserves the full text, splits it into 120-word chunks with a 20-word overlap, embeds the chunks with `sentence-transformers/all-MiniLM-L6-v2` through FastEmbed's ONNX runtime, and stores normalized 384-number vectors in pgvector. This keeps adjacent chunks connected and lets later retrieval compare meaning. The model is public and downloads on the first upload; the first request can take longer. FastEmbed 0.7.4 keeps compatibility with the local Python 3.9 environment while avoiding the multi-gigabyte PyTorch dependency bundle.

Use the bearer token from login:

```sh
curl -i -X POST http://127.0.0.1:8000/evidence \
  -H "Authorization: Bearer <access-token>" \
  -F "file=@/path/to/resume.txt"
```

The response includes the new document ID and chunk count. Each document and chunk is stored with its owning user. The embeddings are produced locally; no resume text is sent to an embedding API.

## Run the backend (Stages 1–4)

From the repository root, install the backend dependencies, apply the schema migration, then start the API:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

In a second terminal, run `curl http://127.0.0.1:8000/health`; a ready API returns `{"status":"ok","database":"ok"}`. Run the backend tests from `backend/` with `pytest`.

## Extract job requirements (Stage 4)

`POST /requirements/extract` accepts a public job description between 50 and 20,000 characters and returns validated requirements with a category (`skill`, `eligibility`, or `responsibility`) and priority (`must-have` or `preferred`). The endpoint is limited to 10 requests per minute per IP. Model output is parsed and validated in the backend, with at most three attempts; the API returns a generic error if the model cannot provide valid JSON.

Configure `LLM_PROVIDER` (`gemini`, `openai`, or `groq`), `LLM_MODEL`, and `LLM_API_KEY` in your ignored root `.env`. Provider calls use HTTPX directly, so no provider SDK is needed. An unset provider returns HTTP 503. Fake-client tests run without an API key. Treat job descriptions as public input; do not send private resume text to this endpoint.

Example, after configuring the provider and starting the API:

```sh
curl -i -X POST http://127.0.0.1:8000/requirements/extract \
  -H "Content-Type: application/json" \
  -d '{"text":"We are hiring a Python engineer. Python experience is required. Docker experience is preferred."}'
```

The success response has a `requirements` array. Each item includes `text`, `category`, and `priority`.

## Match a job against uploaded evidence (Stage 5)

`POST /analysis/match` requires a bearer token and accepts a job description between 50 and 20,000 characters. It extracts requirements, embeds each requirement locally, and searches only chunks owned by the signed-in user. The top three chunks per requirement may be sent to the configured LLM provider for judging. The backend verifies each returned quote as an exact substring of the cited retrieved chunk; an unsupported or unverifiable claim becomes `no_evidence`. The score is calculated in application code: supported must-have requirements count twice as much as supported preferred requirements. Reports are saved under the signed-in account.

Example, using a fresh access token from `POST /auth/login`:

```sh
curl -i -X POST http://127.0.0.1:8000/analysis/match \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"job_description":"We are hiring a Python engineer. Python experience is required. Docker experience is preferred."}'
```

The response includes an analysis ID, a 0–100 score, supported and total requirement counts, and each requirement’s status. Reports are saved under the signed-in account. `supported` results include a source filename and a verified quote; otherwise the status is `no_evidence`. The endpoint is limited to three calls per minute per IP. Because matching sends retrieved resume/project excerpts to the configured LLM provider, use it only when the account owner accepts that transfer.

## Frontend (Stage 6)

The Next.js App Router frontend provides account login, `.txt`/`.md` evidence upload, and job analysis. It keeps the bearer token in page memory only; refreshing or closing the page signs the user out, so the token is not persisted in browser storage. The backend allows only the configured `FRONTEND_ORIGIN` (default `http://localhost:3000`) through CORS for local development.

Use two terminals. In **Terminal 1**, start Docker, apply migrations, and run the API:

```sh
cd "/Users/DELL/Documents/ChatGPT/PROJECT"
docker compose up -d db
cd backend
source .venv/bin/activate
alembic upgrade head
uvicorn app.main:app --reload
```

In **Terminal 2**, install and start the frontend (Node.js 20.9 or newer is required by current Next.js):

```sh
cd "/Users/DELL/Documents/ChatGPT/PROJECT/frontend"
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000`. Sign in with your PlacementPilot account, upload a `.txt` or `.md` resume/project file up to 1 MB, then paste a job description and analyze. The report displays the deterministic score, requirement status, exact verified quote, and source filename. Run frontend client tests with `npm test` from `frontend/`.

## Saved analyses and skill demand (Stage 7)

Every successful `POST /analysis/match` now stores the job description, deterministic score, and validated requirement findings under the signed-in user's account. `GET /analysis/history` returns up to 20 recent reports by default; pass `?limit=1` through `?limit=100` to choose the page size. `GET /analytics/skills` counts each extracted skill once per saved job analysis and returns the most frequently requested skills, including how many reports marked each as must-have. Both endpoints require a bearer token and are rate limited. They never combine data across accounts.

The frontend refreshes saved reports and skill trends after sign-in and after each analysis. Selecting a saved report displays its stored evidence quotes and score without calling the AI provider again.

Apply the new additive database migration before starting the backend:

```sh
cd "/Users/DELL/Documents/ChatGPT/PROJECT/backend"
source .venv/bin/activate
alembic upgrade head
```

Expected output ends with the migration to `0002_persist_analysis_reports` completing successfully. Existing analysis rows, if present, are kept with a zero score; new analyses store their full results.

## Evaluate evidence judgments (Stage 8)

`backend/evaluation/evidence_cases.jsonl` contains 16 labeled synthetic cases. It includes supported examples and close-but-insufficient evidence for unsupported examples. The dataset has no real resumes or contact details. `backend/scripts/evaluate_evidence.py` sends these synthetic snippets to the configured LLM, runs the normal quote-verification and downgrade logic, then reports accuracy, supported precision/recall/F1, confusion counts, and exact-quote coverage.

Run it from **Terminal 1 or a separate terminal**, with the backend environment active:

```sh
cd "/Users/DELL/Documents/ChatGPT/PROJECT/backend"
source .venv/bin/activate
python scripts/evaluate_evidence.py
```

The script needs the same `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY` settings as matching. It sends only these synthetic cases to the provider, with up to three attempts if the response is invalid, and may use your provider quota. It does not read your uploaded evidence or save results. Metrics can vary by model/provider, and this small synthetic set is only directional, not a production-quality benchmark. A successful run prints the case count and metrics; configuration or provider failures exit with an error message that does not include the API key. To evaluate another compatible JSONL file, pass its path as the first argument.

## Containers and CI (Stage 9)

The root `docker-compose.yml` runs PostgreSQL with pgvector, the FastAPI backend, and the Next.js frontend. The backend waits for database readiness, applies Alembic migrations, and then starts the API. The frontend is built with `NEXT_PUBLIC_API_URL`, which must be reachable from the user's browser; the local default is `http://localhost:8000`.

For local container use, prepare the ignored `.env` file and a unique JWT signing key:

```sh
cp .env.example .env
openssl rand -hex 32
```

Copy the generated value into `JWT_SECRET_KEY` in `.env`, then start the stack:

```sh
docker compose up --build
```

Open `http://localhost:3000`. The backend health endpoint is `http://localhost:8000/health`. Stop the services with `docker compose down`; the named `postgres_data` volume remains. `docker compose down -v` also deletes the local database volume.

The database and example credentials are for local development. For a real deployment, use a managed PostgreSQL service with pgvector, unique secrets from the deployment secret store, HTTPS, backups, and a shared rate-limit store such as Redis when running multiple backend instances. Set `FRONTEND_ORIGIN` to the deployed frontend origin and build the frontend with the public API URL. Do not use the development database password or the placeholder JWT key on a public host. The backend image includes FastEmbed and ONNX Runtime; the public embedding model downloads on first use, so allow time for the first upload.

### Free portfolio deployment

The free-tier preview uses two Vercel Hobby projects from this repository (Next.js frontend and FastAPI backend), Supabase Free for PostgreSQL with pgvector, and Upstash Redis Free for shared rate limiting. These are hobby/demo tiers, not production hosting. Supabase Free projects can pause after a week without activity and have a 500 MB database limit. Vercel Functions are serverless, so the shared Redis limiter is required. FastEmbed avoids bundling PyTorch, but the model still downloads on first use and may make a cold request slow; verify evidence upload and matching after deployment.

1. The database is a Supabase project. Enable the `vector` extension and copy the **Session pooler** connection string. Add `?sslmode=require` if it is not already present. Keep its password private.
2. Create a free Upstash Redis database and copy its `rediss://` connection URL for the shared limiter.
3. In Vercel, import this GitHub repository twice. For the frontend project, set Root Directory to `frontend` and add `NEXT_PUBLIC_API_URL` with the backend project's Vercel URL. For the backend project, set Root Directory to `backend` and add `DATABASE_URL`, `RATE_LIMIT_STORAGE_URI`, `JWT_SECRET_KEY`, `FRONTEND_ORIGIN`, `LLM_PROVIDER`, `LLM_MODEL`, and `LLM_API_KEY`. Use the Supabase pooler URL, Upstash URL, and a randomly generated JWT key. These values are provider environment variables; never commit them.
4. Deploy the backend, then set `FRONTEND_ORIGIN` to the exact frontend URL (no trailing slash) and redeploy the backend. Deploy the frontend with `NEXT_PUBLIC_API_URL` set to the backend URL.
5. Register a test account and verify login, evidence upload, and analysis. The first upload can take longer while the embedding model loads.

Vercel Hobby, Supabase Free, and Upstash Free have provider-enforced quotas and limits that can change. If the model cannot fit or run reliably within Vercel Hobby limits, the full app will need a larger backend plan; a frontend-only deployment would not provide working login or analysis.

`.github/workflows/ci.yml` runs backend pytest, frontend type checking and tests, and a production frontend build on pushes and pull requests. CI uses only fake/test dependencies and no LLM key.

## Project stages

0. Repository setup and local PostgreSQL + pgvector
1. FastAPI skeleton and database foundation
2. Authentication and API protections
3. Resume and README evidence ingestion
4. Job requirement extraction
5. Evidence retrieval, judging, quote verification, and deterministic scoring
6. Frontend analysis flow
7. Saved analyses and skill-demand analytics
8. Labeled synthetic evaluation data and script
9. CI and deployment
10. Documentation and interview preparation

See [`docs/PORTFOLIO_HANDOFF.md`](docs/PORTFOLIO_HANDOFF.md) for project summary, resume bullet drafts, interview preparation, and a safe screenshot checklist.

## Data and privacy

Public examples will use public job-description text only. Personal resume content, phone numbers, and email addresses must not be published or committed.

