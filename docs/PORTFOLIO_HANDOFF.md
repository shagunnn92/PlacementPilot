# PlacementPilot portfolio handoff

## Project summary

PlacementPilot is a full-stack application that compares a job description with user-uploaded resume or project text. It extracts categorized requirements, retrieves account-owned evidence, asks a configured LLM to judge relevance, verifies every supported quote against the retrieved text, and computes the coverage score deterministically. Users can review saved reports and aggregate skill demand across their own analyses.

## Resume bullet drafts

Use only bullets that match the code you can explain and demonstrate. Add measured results only after collecting reproducible measurements.

- Built PlacementPilot, a full-stack job-to-resume matching app with a Next.js and TypeScript frontend, FastAPI backend, PostgreSQL, and pgvector.
- Implemented account-protected resume ingestion, overlapping text chunks, local sentence-transformer embeddings, and per-user vector retrieval.
- Added evidence-grounded requirement judging with exact quote verification and deterministic must-have weighted scoring; unverifiable claims are downgraded to no evidence.
- Persisted match reports per account and built skill-demand analytics that count each skill once per saved job analysis.
- Added a synthetic labeled evaluation script and Docker Compose/GitHub Actions workflows for local operation and continuous integration.

Do not claim production readiness, benchmark-level accuracy, or real-world model quality based on the 16-case synthetic evaluation. A prior local run scored 16/16 on that small set; provider/model changes can change the result.

## Interview preparation

### 1. Why is the score deterministic if an LLM is used?

The LLM helps judge whether retrieved evidence relates to a requirement. The application verifies the returned quote against the retrieved chunk and calculates the score itself, so the model cannot choose the score.

### 2. How does the app avoid claiming unsupported skills?

It retrieves account-owned chunks, accepts a supported result only when the quoted text is an exact substring of the cited retrieved chunk, and otherwise returns no evidence.

### 3. Why use vector embeddings and pgvector?

Embeddings help retrieve semantically related resume passages even when wording differs from the job description. pgvector keeps the vectors next to the relational user/document data and supports similarity search.

### 4. How do you keep one user's data separate from another's?

Protected routes use the authenticated user ID in evidence retrieval and report queries. Documents, chunks, and saved analyses are associated with that account.

### 5. Why split documents into overlapping chunks?

Chunking keeps retrieval focused and limits the text sent for judging. A small overlap helps preserve context when a useful sentence crosses a chunk boundary.

### 6. Why not let the LLM calculate the match score?

Scoring requirements in application code makes the weighting rule explicit and repeatable. Must-have requirements have twice the weight of preferred requirements.

### 7. What happens when a quote is fabricated or paraphrased?

The quote verifier rejects it unless it appears exactly in the retrieved text. That result is downgraded to no evidence.

### 8. What does the evaluation score prove?

The included 16 synthetic cases are a directional check for expected behavior. They are too small and artificial to establish production quality; broader human-labeled and representative data is needed.

### 9. What are the deployment limitations?

The example Compose setup is for local use. The in-memory rate limiter is not shared between replicas, the backend image is large because it includes PyTorch and sentence-transformers, and a public deployment needs managed PostgreSQL/pgvector, secret management, HTTPS, backups, and shared limiter storage.

### 10. What data is sent to the configured LLM provider?

Requirement extraction sends job-description text. Matching sends the retrieved resume/project excerpts selected for a requirement. Embeddings are generated locally. Users should configure a provider they trust and understand this transfer.

## Screenshot checklist

Keep portfolio screenshots synthetic. Do not capture the real resume filename, personal contact details, actual resume quotes, account email, access tokens, or API keys.

Suggested screenshots:

1. **Analysis flow:** use a synthetic profile and synthetic job description, showing the score and a supported quote beside a no-evidence requirement.
2. **Saved reports and skill demand:** use at least two synthetic job analyses so the per-job counts are clear.
3. **Local architecture/run state:** show the application running without showing terminal environment variables or secret files.

Before sharing, zoom in and inspect every visible panel and browser bar. Crop or blur account-specific text only with a local image editor, then re-check the exported file. Place approved images in `docs/screenshots/` and add Markdown image links here or in the README.

## Demo setup

For a portfolio demo, create a separate account and use a synthetic resume such as:

```text
PROJECT: Inventory API
Built a Python REST API with FastAPI and PostgreSQL.
Added pytest tests for validation and error handling.
Deployed the service with Docker.
```

Pair it with a short synthetic job description that asks for Python APIs, PostgreSQL, automated tests, and AWS deployment. This produces both supported evidence and honest gaps without using personal documents. Do not reuse a real account's saved reports in public screenshots.
