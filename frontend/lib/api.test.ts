import { afterEach, describe, expect, it, vi } from "vitest";

import { analyze, login, uploadEvidence } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("frontend API client", () => {
  it("logs in and returns the bearer token response", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ access_token: "test-token", token_type: "bearer" }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(login("demo@example.com", "local-test-password")).resolves.toEqual({
      access_token: "test-token",
      token_type: "bearer",
    });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/auth/login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ email: "demo@example.com", password: "local-test-password" }),
      }),
    );
  });

  it("sends the token and job description to the matching endpoint", async () => {
    const match = { score: 50, supported_count: 1, total_count: 2, requirements: [] };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(match), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(analyze("test-token", "A sufficiently long job description.")).resolves.toEqual(match);
    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/analysis/match",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: "Bearer test-token" }),
        body: JSON.stringify({ job_description: "A sufficiently long job description." }),
      }),
    );
  });

  it("preserves API status codes for the UI to handle", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ detail: "Invalid or missing access token" }), { status: 401 }),
    ));

    await expect(analyze("expired-token", "A job description.")).rejects.toMatchObject({
      status: 401,
      message: "Invalid or missing access token",
    });
  });

  it("uploads a text file with the bearer token using multipart form data", async () => {
    const uploaded = { document_id: 1, filename: "resume.txt", chunk_count: 1, character_count: 18 };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(uploaded), { status: 201 }));
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["Built a Python API."], "resume.txt", { type: "text/plain" });

    await expect(uploadEvidence("test-token", file)).resolves.toEqual(uploaded);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.headers).toEqual({ Authorization: "Bearer test-token" });
    expect(init.body).toBeInstanceOf(FormData);
  });

  it("shows a useful message when the backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await expect(login("demo@example.com", "password")).rejects.toThrow(
      "Can’t reach the API. Check that the backend is running.",
    );
  });
});
