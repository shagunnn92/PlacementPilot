# PlacementPilot

PlacementPilot is a job-description-to-resume matcher designed to show its evidence. It is intended to compare requirements from a job description with skills and project details supported by a user's resume and project READMEs, then report evidence, gaps, and skill-demand trends.

## Project status

Stages 0–3: repository, API, authentication, and protected evidence ingestion are complete. Requirement extraction, matching, analytics, and evaluation are still planned.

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

## Run the backend (Stages 1–3)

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

## Planned stages

0. Repository setup and local PostgreSQL + pgvector
1. FastAPI skeleton and database foundation
2. Authentication and API protections
3. Resume and README evidence ingestion
4. Job requirement extraction
5. Evidence retrieval, judging, and deterministic scoring
6. Frontend analysis flow
7. Skill-demand analytics
8. Evaluation
9. CI and deployment
10. Documentation and interview preparation

## Data and privacy

Public examples will use public job-description text only. Personal resume content, phone numbers, and email addresses must not be published or committed.

