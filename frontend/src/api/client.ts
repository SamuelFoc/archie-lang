import type {
  Build,
  BuildManifest,
  Graph,
  Job,
  JobEvent,
  Project,
  ProjectInput,
  Providers,
  ProjectResponse,
  ProjectSummary,
  RunResult,
  TestReport,
  ValidationIssue,
  ValidationResponse,
} from "./types";

const BASE = "/api";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly details: string[] = [],
    /** HTTP status; 0 when the backend could not be reached. */
    public readonly status = 0,
    /** 409 for a project that is already building: the running job. */
    public readonly jobId: string | null = null,
  ) {
    super(message);
  }

  get offline(): boolean {
    return this.status === 0;
  }
}

function describeIssues(detail: unknown): string[] {
  if (typeof detail === "string") return [detail];
  if (!Array.isArray(detail)) return [];
  return (detail as (ValidationIssue | string)[]).map((issue) => {
    if (typeof issue === "string") return issue;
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
    let jobId: string | null = null;
    try {
      const body = (await response.json()) as { detail?: unknown; job_id?: unknown };
      details = describeIssues(body.detail);
      if (typeof body.job_id === "string") jobId = body.job_id;
    } catch {
      // Non-JSON error body.
    }
    const message =
      response.status === 409 && details[0] ? details[0] : `Request failed (${response.status})`;
    throw new ApiError(message, response.status === 409 ? [] : details, response.status, jobId);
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
  getGraph: (id: string) =>
    request<Graph>(`/projects/${encodeURIComponent(id)}/graph`),
  getProviders: () => request<Providers>("/providers"),
  startBuild: (
    id: string,
    provider: string | null,
    reasoningEffort: string | null,
    regenerate = false,
    composition = "default",
  ) =>
    request<Job>(`/projects/${encodeURIComponent(id)}/builds`, {
      method: "POST",
      body: JSON.stringify({
        provider,
        reasoning_effort: reasoningEffort,
        regenerate,
        composition,
      }),
    }),
  runTests: (buildId: string, scope: { component_id?: string; method?: string } = {}) =>
    request<TestReport>(`/builds/${encodeURIComponent(buildId)}/test`, {
      method: "POST",
      body: JSON.stringify(scope),
    }),
  listBuilds: (id: string) =>
    request<BuildManifest[]>(`/projects/${encodeURIComponent(id)}/builds`),
  getJob: (id: string) => request<Job>(`/jobs/${encodeURIComponent(id)}`),
  validateProject: (id: string) =>
    request<ValidationResponse>(`/projects/${encodeURIComponent(id)}/validate`, {
      method: "POST",
    }),
  getBuild: (id: string) => request<Build>(`/builds/${encodeURIComponent(id)}`),
  getBuildSource: (id: string) => request<Project>(`/builds/${encodeURIComponent(id)}/source`),
  runBuild: (id: string, args: Record<string, unknown>) =>
    request<RunResult>(`/builds/${encodeURIComponent(id)}/run`, {
      method: "POST",
      body: JSON.stringify({ arguments: args }),
    }),
};

const EVENT_TYPES = [
  "build_started",
  "validation_failed",
  "generation_started",
  "method_started",
  "method_repair",
  "method_completed",
  "method_cached",
  "method_failed",
  "generation_finished",
  "build_finished",
  "build_error",
];

/**
 * Follow a build job's server-sent events until it ends; resolves with the
 * final job. EventSource reconnects automatically using Last-Event-ID.
 */
export function followJob(jobId: string, onEvent: (event: JobEvent) => void): Promise<Job> {
  return new Promise((resolve, reject) => {
    const source = new EventSource(`${BASE}/jobs/${encodeURIComponent(jobId)}/events`);
    for (const type of EVENT_TYPES) {
      source.addEventListener(type, (message: MessageEvent<string>) => {
        onEvent({
          id: Number(message.lastEventId),
          type,
          data: JSON.parse(message.data) as Record<string, unknown>,
        });
      });
    }
    source.addEventListener("end", (message: MessageEvent<string>) => {
      source.close();
      resolve(JSON.parse(message.data) as Job);
    });
    source.onerror = () => {
      // Transient errors reconnect; a closed stream means the server is gone.
      if (source.readyState === EventSource.CLOSED) {
        reject(new ApiError("Lost connection to the build."));
      }
    };
  });
}
