"use client";

import { FormEvent, useState } from "react";
import {
  analyze,
  ApiRequestError,
  getAnalysisHistory,
  getSkillDemand,
  login,
  MatchResponse,
  SavedAnalysis,
  SkillDemandResponse,
  uploadEvidence,
} from "@/lib/api";

const SAMPLE_JOB =
  "We are hiring a Python engineer. Python experience is required. Docker experience is preferred.";

function errorMessage(error: unknown, action: "login" | "analysis"): string {
  if (!(error instanceof ApiRequestError)) return "Something went wrong. Please try again.";
  if (error.status === 0) return error.message;
  if (error.status === 401 && action === "analysis") return "Your session expired. Sign in again to continue.";
  if (error.status === 429) return "Too many requests. Wait a minute, then try again.";
  if (error.status === 502) return "The AI provider could not complete this request. Please retry shortly.";
  if (error.status === 503) return "The API or local embedding service is unavailable. Check that setup is complete.";
  return error.message;
}

export default function HomePage() {
  const [token, setToken] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [jobDescription, setJobDescription] = useState("");
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [uploadMessage, setUploadMessage] = useState("");
  const [result, setResult] = useState<MatchResponse | null>(null);
  const [history, setHistory] = useState<SavedAnalysis[]>([]);
  const [skillDemand, setSkillDemand] = useState<SkillDemandResponse | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await login(email, password);
      setToken(response.access_token);
      setPassword("");
      setResult(null);
      await refreshDashboard(response.access_token);
    } catch (reason) {
      setError(errorMessage(reason, "login"));
    } finally {
      setBusy(false);
    }
  }

  async function handleAnalysis(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const report = await analyze(token, jobDescription);
      setResult(report);
      await refreshDashboard(token);
    } catch (reason) {
      if (reason instanceof ApiRequestError && reason.status === 401) setToken("");
      setError(errorMessage(reason, "analysis"));
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !evidenceFile) return;
    const extension = evidenceFile.name.split(".").pop()?.toLowerCase();
    if (!extension || !["txt", "md"].includes(extension)) {
      setError("Choose a plain text (.txt) or Markdown (.md) file.");
      return;
    }
    if (evidenceFile.size > 1_000_000) {
      setError("That file is larger than 1 MB. Choose a smaller text file.");
      return;
    }
    setBusy(true);
    setError("");
    setUploadMessage("");
    try {
      const uploaded = await uploadEvidence(token, evidenceFile);
      setUploadMessage(`${uploaded.filename} added · ${uploaded.chunk_count} evidence chunk${uploaded.chunk_count === 1 ? "" : "s"}`);
      setEvidenceFile(null);
    } catch (reason) {
      if (reason instanceof ApiRequestError && reason.status === 401) setToken("");
      setError(errorMessage(reason, "analysis"));
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    setToken("");
    setResult(null);
    setJobDescription("");
    setError("");
    setHistory([]);
    setSkillDemand(null);
  }

  async function refreshDashboard(accessToken: string) {
    try {
      const [saved, demand] = await Promise.all([
        getAnalysisHistory(accessToken),
        getSkillDemand(accessToken),
      ]);
      setHistory(saved);
      setSkillDemand(demand);
    } catch {
      // Keep login or a completed analysis usable if optional dashboard data fails.
      setError("Could not refresh saved reports and skill trends. Try again shortly.");
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="#top" aria-label="PlacementPilot home">
          <span className="brand-mark" aria-hidden="true">P</span>
          <span>Placement<span className="brand-light">Pilot</span></span>
        </a>
        <span className="topbar-note">Evidence-first career tools</span>
        {token ? <button className="text-button" type="button" onClick={signOut}>Sign out</button> : null}
      </header>

      <section className="intro" id="top">
        <div className="eyebrow"><span className="eyebrow-dot" /> YOUR NEXT ROLE, WITH RECEIPTS</div>
        <h1>Know where your experience <em>meets the role.</em></h1>
        <p className="intro-copy">
          Compare a job description with the work documented in your resume and projects.
          Every supported match comes with a quote you can check.
        </p>
      </section>

      {!token ? (
        <section className="login-card card" aria-labelledby="login-title">
          <div className="card-kicker">YOUR WORKSPACE</div>
          <h2 id="login-title">Sign in to continue</h2>
          <p className="muted">Your resume evidence is private to your account.</p>
          <form className="form" onSubmit={handleLogin}>
            <label htmlFor="email">Email</label>
            <input
              autoComplete="username"
              id="email"
              name="email"
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              required
              type="email"
              value={email}
            />
            <label htmlFor="password">Password</label>
            <input
              autoComplete="current-password"
              id="password"
              name="password"
              onChange={(event) => setPassword(event.target.value)}
              required
              type="password"
              value={password}
            />
            {error ? <p className="error-message" role="alert">{error}</p> : null}
            <button className="primary-button" disabled={busy} type="submit">
              {busy ? "Signing in…" : "Sign in"}<span aria-hidden="true">→</span>
            </button>
          </form>
          <p className="privacy-note"><span aria-hidden="true">▣</span> Passwords are sent only to your local PlacementPilot API.</p>
        </section>
      ) : (
        <section className="workspace">
          <div className="flow-column">
          <div className="upload-card card">
            <div className="card-kicker">YOUR EVIDENCE</div>
            <h2>Add resume or project text</h2>
            <p className="muted">Upload a .txt or .md file, up to 1 MB. Your evidence is attached to your account.</p>
            <form className="upload-form" onSubmit={handleUpload}>
              <input
                accept=".txt,.md,text/plain,text/markdown"
                aria-label="Resume or project text file"
                onChange={(event) => setEvidenceFile(event.target.files?.[0] ?? null)}
                type="file"
              />
              <button className="secondary-button" disabled={busy || !evidenceFile} type="submit">
                {busy ? "Uploading…" : "Upload evidence"}
              </button>
            </form>
            {uploadMessage ? <p className="success-message" role="status">{uploadMessage}</p> : null}
          </div>
          <div className="analysis-card card">
            <div className="section-heading">
              <div>
                <div className="card-kicker">ROLE ANALYSIS</div>
                <h2>Paste a job description</h2>
              </div>
              <span className="step-pill">01 <span>/</span> 02</span>
            </div>
            <p className="muted">We’ll compare its requirements to evidence already uploaded to your account.</p>
            <form className="form" onSubmit={handleAnalysis}>
              <label htmlFor="job-description">Job description</label>
              <textarea
                id="job-description"
                maxLength={20_000}
                minLength={50}
                onChange={(event) => setJobDescription(event.target.value)}
                placeholder="Paste the role responsibilities and qualifications here…"
                required
                rows={9}
                value={jobDescription}
              />
              <div className="field-footer">
                <span>50–20,000 characters</span>
                <span>{jobDescription.length.toLocaleString()} / 20,000</span>
              </div>
              {error ? <p className="error-message" role="alert">{error}</p> : null}
              <button className="primary-button" disabled={busy || jobDescription.trim().length < 50} type="submit">
                {busy ? <><span className="spinner" aria-hidden="true" /> Analyzing evidence…</> : <>Analyze this role <span aria-hidden="true">→</span></>}
              </button>
              <p className="provider-note">For matching, the best retrieved resume/project excerpts are sent to your configured AI provider for judging.</p>
            </form>
          </div>
          </div>
          <div className="report-column">
            {result ? (
              <MatchResults result={result} />
            ) : null}
            <SavedReports analyses={history} onSelect={(analysis) => {
              setResult(analysis);
              setJobDescription(analysis.job_description);
            }} />
            <SkillDemandPanel demand={skillDemand} />
          </div>
        </section>
      )}

      <footer className="footer">
        <span>PLACEMENTPILOT <span className="footer-separator">/</span> BUILT AROUND EVIDENCE</span>
        <span>Claims without a verified quote are shown as no evidence.</span>
      </footer>
    </main>
  );
}

function SavedReports({
  analyses,
  onSelect,
}: {
  analyses: SavedAnalysis[];
  onSelect: (analysis: SavedAnalysis) => void;
}) {
  return (
    <section className="dashboard-card card" aria-labelledby="saved-reports-title">
      <div className="card-kicker">YOUR WORKSPACE</div>
      <h2 id="saved-reports-title">Saved match reports</h2>
      {analyses.length === 0 ? (
        <p className="muted">Your reports will appear here after you analyze a job description.</p>
      ) : (
        <ul className="saved-list">
          {analyses.map((analysis) => (
            <li key={analysis.analysis_id}>
              <button className="saved-report-button" type="button" onClick={() => onSelect(analysis)}>
                <span className="saved-report-title">{analysis.job_description.slice(0, 110)}{analysis.job_description.length > 110 ? "…" : ""}</span>
                <span className="saved-report-meta">{new Date(analysis.created_at).toLocaleString()} · {analysis.score}/100</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function SkillDemandPanel({ demand }: { demand: SkillDemandResponse | null }) {
  return (
    <section className="dashboard-card card" aria-labelledby="skill-demand-title">
      <div className="card-kicker">YOUR JOB SEARCH</div>
      <h2 id="skill-demand-title">Skill demand</h2>
      {!demand || demand.analyzed_job_count === 0 ? (
        <p className="muted">Analyze jobs to see which extracted skills appear most often.</p>
      ) : (
        <>
          <p className="muted">Based on {demand.analyzed_job_count} saved job {demand.analyzed_job_count === 1 ? "analysis" : "analyses"}.</p>
          <ul className="skill-demand-list">
            {demand.skills.map((item) => (
              <li key={item.skill}>
                <span>{item.skill}</span>
                <span>{item.job_count} {item.job_count === 1 ? "job" : "jobs"} · {item.must_have_job_count} must-have</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function MatchResults({ result }: { result: MatchResponse }) {
  return (
    <section className="results" aria-labelledby="results-title" aria-live="polite">
      <div className="section-heading result-heading">
        <div>
          <div className="card-kicker">YOUR MATCH REPORT</div>
          <h2 id="results-title">Evidence coverage</h2>
        </div>
        <span className="score-number">{result.score}<small>/100</small></span>
      </div>
      <div className="score-track" aria-label={`Evidence coverage score: ${result.score} out of 100`}>
        <span style={{ width: `${result.score}%` }} />
      </div>
      <p className="score-caption">
        {result.supported_count} of {result.total_count} requirements have supporting evidence. Must-have requirements carry twice the score weight.
      </p>
      <div className="requirement-list">
        {result.requirements.map((item, index) => (
          <article className="requirement-card" key={`${item.requirement}-${index}`}>
            <div className="requirement-topline">
              <span className="requirement-index">{String(index + 1).padStart(2, "0")}</span>
              <div className="badges">
                <span className="badge">{item.category}</span>
                <span className={`badge ${item.priority === "must-have" ? "badge-priority" : ""}`}>{item.priority}</span>
              </div>
              <span className={`status ${item.status === "supported" ? "status-supported" : "status-empty"}`}>
                <span aria-hidden="true">{item.status === "supported" ? "✓" : "—"}</span>
                {item.status === "supported" ? "Supported" : "No evidence"}
              </span>
            </div>
            <h3>{item.requirement}</h3>
            {item.status === "supported" && item.quote ? (
              <blockquote>“{item.quote}”</blockquote>
            ) : (
              <p className="no-evidence-copy">No matching resume or project evidence was verified for this requirement.</p>
            )}
            {item.source_filename ? <p className="source-label">SOURCE <span>{item.source_filename}</span></p> : null}
          </article>
        ))}
      </div>
      <p className="score-disclaimer">This score reflects evidence found in uploaded material. It is not a hiring recommendation.</p>
    </section>
  );
}

export { errorMessage, SAMPLE_JOB };
