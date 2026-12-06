# PlacementPilot

PlacementPilot is a job-description-to-resume matcher designed to show its evidence. It is intended to compare requirements from a job description with skills and project details supported by a user's resume and project READMEs, then report evidence, gaps, and skill-demand trends.

## Project status

Stages 0–6: repository, API, authentication, protected evidence ingestion, validated job requirement extraction, evidence-grounded matching, and a local frontend flow are complete. Analytics and evaluation are still planned.

## Planned architecture

- **Frontend:** Next.js, React, TypeScript
- **Backend:** Python, FastAPI, Pydantic
- **Database:** PostgreSQL with pgvector
- **LLM integration:** provider-swappable client selected through environment configuration
- **Quality:** pytest, deterministic scoring, quote verification, and a labelled evaluation set

## Start the local database

1. Copy `.env.example` to `.env` if you want to customize the local database settings.
2. Run `docker compose up -d db`.
3. Check readiness with `docker compose ps`.

The database is for local development. Do not use the example credentials for a public deployment.

Authentication uses Argon2 password hashes and 30-minute JWT access tokens. Before testing login locally, set `JWT_SECRET_KEY` in the root `.env` to a random value generated with `openssl rand -hex 32`. Health and authenticated-user lookups are limited to 120 requests per minute per IP; registration and login are limited to 5 per minute per IP. The default in-memory limiter is for local/single-process use; a multi-instance deployment needs shared storage such as Redis.

The auth API accepts JSON credentials at `POST /auth/register` and `POST /auth/login`. Login returns a bearer access token. Send it as `Authorization: Bearer <token>` to the protected `GET /auth/me` endpoint. Passwords must be 8–128 characters; the API returns the same login error for an unknown email and an incorrect password.

## Upload evidence (Stage 3)

The protected `POST /evidence` endpoint accepts `.txt` and `.md` multipart uploads up to 1 MB. It preserves the full text, splits it into 120-word chunks with a 20-word overlap, embeds the chunks with `sentence-transformers/all-MiniLM-L6-v2`, and stores the normalized 384-number vectors in pgvector. This keeps adjacent chunks connected and lets later retrieval compare meaning. The model is public and downloads on the first upload; the first request can take longer. The Python 3.9 environment pins Sentence Transformers 3.4.1 because newer releases require Python 3.10 or later.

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

`POST /analysis/match` requires a bearer token and accepts a job description between 50 and 20,000 characters. It extracts requirements, embeds each requirement locally, and searches only chunks owned by the signed-in user. The top three chunks per requirement may be sent to the configured LLM provider for judging. The backend verifies each returned quote as an exact substring of the cited retrieved chunk; an unsupported or unverifiable claim becomes `no_evidence`. The score is calculated in application code: supported must-have requirements count twice as much as supported preferred requirements. The analysis is returned but not persisted in this stage.

Example, using a fresh access token from `POST /auth/login`:

```sh
curl -i -X POST http://127.0.0.1:8000/analysis/match \
  -H "Authorization: Bearer <access-token>" \
  -H "Content-Type: application/json" \
  -d '{"job_description":"We are hiring a Python engineer. Python experience is required. Docker experience is preferred."}'
```

The response includes a 0–100 score, supported and total requirement counts, and each requirement’s status. `supported` results include a source filename and a verified quote; otherwise the status is `no_evidence`. The endpoint is limited to three calls per minute per IP. Because matching sends retrieved resume/project excerpts to the configured LLM provider, use it only when the account owner accepts that transfer.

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

## Planned stages

0. Repository setup and local PostgreSQL + pgvector
1. FastAPI skeleton and database foundation
2. Authentication and API protections
3. Resume and README evidence ingestion
4. Job requirement extraction
5. Evidence retrieval, judging, quote verification, and deterministic scoring
6. Frontend analysis flow
7. Skill-demand analytics
8. Evaluation
9. CI and deployment
10. Documentation and interview preparation

## Data and privacy

Public examples will use public job-description text only. Personal resume content, phone numbers, and email addresses must not be published or committed.

