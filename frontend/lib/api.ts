export type LoginResponse = {
  access_token: string;
  token_type: "bearer";
};

export type RequirementMatch = {
  requirement: string;
  category: "skill" | "eligibility" | "responsibility";
  priority: "must-have" | "preferred";
  status: "supported" | "no_evidence";
  quote: string | null;
  source_filename: string | null;
  similarity: number | null;
};

export type MatchResponse = {
  analysis_id: number;
  score: number;
  supported_count: number;
  total_count: number;
  requirements: RequirementMatch[];
};

export type SavedAnalysis = MatchResponse & {
  created_at: string;
  job_description: string;
};

export type SkillDemand = {
  skill: string;
  job_count: number;
  must_have_job_count: number;
};

export type SkillDemandResponse = {
  analyzed_job_count: number;
  skills: SkillDemand[];
};

export type EvidenceUploadResponse = {
  document_id: number;
  filename: string;
  chunk_count: number;
  character_count: number;
};

export class ApiRequestError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiRequestError";
  }
}

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

async function requestJson<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiRequestError(0, "Can’t reach the API. Check that the backend is running.");
  }

  const payload = (await response.json().catch(() => ({}))) as {
    detail?: string;
  };
  if (!response.ok) {
    throw new ApiRequestError(response.status, payload.detail ?? "The request failed. Please try again.");
  }
  return payload as T;
}

export function login(email: string, password: string): Promise<LoginResponse> {
  return requestJson<LoginResponse>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function analyze(token: string, jobDescription: string): Promise<MatchResponse> {
  return requestJson<MatchResponse>("/analysis/match", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ job_description: jobDescription }),
  });
}

export function getAnalysisHistory(token: string): Promise<SavedAnalysis[]> {
  return requestJson<SavedAnalysis[]>("/analysis/history", {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function getSkillDemand(token: string): Promise<SkillDemandResponse> {
  return requestJson<SkillDemandResponse>("/analytics/skills", {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function uploadEvidence(token: string, file: File): Promise<EvidenceUploadResponse> {
  const form = new FormData();
  form.append("file", file);
  return requestJson<EvidenceUploadResponse>("/evidence", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
}
