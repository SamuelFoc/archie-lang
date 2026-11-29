import type {
  ProjectInput,
  ProjectResponse,
  ProjectSummary,
  ValidationIssue,
} from "./types";

const BASE = "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly details: string[] = [],
  ) {
    super(message);
  }
}

function describeIssues(detail: unknown): string[] {
  if (typeof detail === "string") return [detail];
  if (!Array.isArray(detail)) return [];
  return (detail as ValidationIssue[]).map((issue) => {
    // Drop the leading "body" segment FastAPI adds.
    const loc = issue.loc.filter((part) => part !== "body").join(".");
    return loc ? `${loc}: ${issue.msg}` : issue.msg;
  });
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(BASE + path, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("Cannot reach the Archie backend. Is it running?");
  }
  if (!response.ok) {
    let details: string[] = [];
    try {
      const body = (await response.json()) as { detail?: unknown };
      details = describeIssues(body.detail);
    } catch {
      // Non-JSON error body.
    }
    throw new ApiError(`Request failed (${response.status})`, details);
  }
  return (await response.json()) as T;
}

export const api = {
  listProjects: () => request<ProjectSummary[]>("/projects"),
  createProject: (name: string) =>
    request<ProjectResponse>("/projects", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  getProject: (id: string) =>
    request<ProjectResponse>(`/projects/${encodeURIComponent(id)}`),
  saveProject: (id: string, project: ProjectInput) =>
    request<ProjectResponse>(`/projects/${encodeURIComponent(id)}`, {
      method: "PUT",
      body: JSON.stringify(project),
    }),
};
