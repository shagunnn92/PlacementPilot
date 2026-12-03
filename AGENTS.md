# PlacementPilot contributor rules

## Project goal
Build PlacementPilot as an honest job-description-to-resume matcher with skill-demand analytics. Never claim a skill is supported unless retrieved user evidence supports it.

## Learning and workflow
- Teach the concept and provide a short plan before starting each stage.
- Complete only the current numbered stage. Do not start the next stage until the user says “next”.
- Keep files small and explain non-obvious choices with comments.
- Add tests for implemented logic when that stage calls for code and tests.
- After each stage, explain each file added or changed, provide exact run commands and expected output, commit with a clear message, and ask one question to check understanding.
- If a command fails, explain how to diagnose it before changing course.
- Be accurate about what has been implemented and tested; report weak evaluation results honestly.

## Security and privacy
- Never commit secrets, tokens, passwords, or private resume/contact information.
- Keep real credentials in ignored local environment files; maintain `.env.example` with placeholders only.
- Use only public job-description text in public samples. Remove phone numbers and email addresses from anything public.
- Store and access user data per account as later stages add authentication and persistence.

## Architecture constraints
- Frontend: Next.js, React, TypeScript.
- Backend: Python, FastAPI, Pydantic.
- Database: PostgreSQL with pgvector.
- Keep the LLM provider behind a small swappable interface, configured through environment variables.
- Apply an explicit SlowAPI rate limit to every API route. Use stricter limits for credential endpoints. The in-memory limiter is only for local/single-process development; deployments with multiple app instances need shared storage.
- Compute match scores deterministically in application code, not with an LLM.
- Verify every evidence quote against retrieved text in application code. Reject invalid quotes and ultimately downgrade unsupported claims to “no evidence”.

## Stage order
0. Repository setup and local PostgreSQL + pgvector.
1. FastAPI skeleton, database connection, migrations, tables, health endpoint.
2. Authentication, protected routes, rate limiting, and tests.
3. Evidence ingestion, chunking, embeddings, and pgvector storage.
4. Validated requirement extraction with retry/error handling and fake-client tests.
5. Evidence retrieval, judging, quote verification, downgrade rules, and deterministic scoring.
6. Frontend login and analysis flow.
7. Stored analyses and skill-demand analytics.
8. Labelled evaluation data and evaluation script.
9. Dockerfiles, CI, and deployment instructions.
10. Final documentation, screenshots, resume bullets, and interview questions.

