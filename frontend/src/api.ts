import type {
  AzureOverview,
  CloudStatus,
  EvaluationData,
  HealthInfo,
  JobProgress,
  ProjectData,
  ProjectSummary,
  ReviewStatus,
  WaveformResponse,
} from "./types";

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
  } catch {
    // ignore parse failures
  }
  return `Request failed (${res.status}).`;
}

export async function apiJson<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: async (): Promise<HealthInfo> => {
    const res = await fetch("/api/health");
    if (!res.ok && res.status !== 503) throw new Error(await parseError(res));
    const health = await res.json();
    if (typeof health.ok !== "boolean") throw new Error("Invalid health response.");
    return health;
  },
  status: () => apiJson<CloudStatus>("/api/status"),
  azureOverview: () => apiJson<AzureOverview>("/api/azure/overview"),
  azureTest: (service: "speech" | "vision" | "foundry") =>
    apiJson<{ service: string; status: string; message: string; details?: Record<string, unknown> }>("/api/azure/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ service }),
    }),
  evaluation: () => apiJson<EvaluationData>("/api/evaluation"),
  listProjects: () => apiJson<ProjectSummary[]>("/api/projects"),
  openSample: () => apiJson<ProjectData>("/api/sample", { method: "POST" }),
  getProject: (job: string) => apiJson<ProjectData>(`/api/projects/${job}`),
  renameProject: (job: string, title: string) =>
    apiJson<ProjectData>(`/api/projects/${job}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }),
  duplicateProject: (job: string) => apiJson<ProjectData>(`/api/projects/${job}/duplicate`, { method: "POST" }),
  deleteProject: (job: string) => apiJson<{ deleted: string }>(`/api/projects/${job}`, { method: "DELETE" }),
  waveform: (job: string) => apiJson<WaveformResponse>(`/api/projects/${job}/waveform`),
  saveReview: (
    job: string,
    cues: Array<{ id: number; text: string; review_status: ReviewStatus; at?: number }>,
    revision: number,
    transcript: string[]
  ) =>
    apiJson<ProjectData>(`/api/projects/${job}/review`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cues, revision, transcript }),
    }),
  createCue: (job: string, at: number, text: string, revision: number) =>
    apiJson<ProjectData>(`/api/projects/${job}/cues?revision=${revision}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ at, text }),
    }),
  deleteCue: (job: string, cueId: number, revision: number) =>
    apiJson<ProjectData>(`/api/projects/${job}/cues/${cueId}?revision=${revision}`, { method: "DELETE" }),
  regenerateCue: (job: string, cueId: number, provider: "local" | "foundry", forceOverwrite: boolean, revision: number) =>
    apiJson<{
      applied: boolean;
      human_protected: boolean;
      proposed_text: string;
      provider: string;
      project: ProjectData;
    }>(`/api/projects/${job}/cues/${cueId}/regenerate?revision=${revision}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider, force_overwrite: forceOverwrite }),
    }),
  reanalyze: (job: string, params: { revision: number; mode: "offline" | "hybrid"; stt: string; tts: string; ocr: string }) =>
    apiJson<ProjectData>(`/api/projects/${job}/reanalyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    }),
  previewCue: (job: string, cueId: number, text: string, tts: "local" | "azure", voice: string, rate: number) =>
    apiJson<{ url: string; duration: number; provider: string }>(`/api/${job}/cues/${cueId}/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, tts, voice, rate }),
    }),
  renderAsync: (
    job: string,
    cues: Array<{ id: number; text: string }>,
    voice: string,
    rate: number,
    revision: number,
    fitPauses: boolean
  ) =>
    apiJson<{ job_id: string; project_id: string; status: string }>(`/api/${job}/render-async`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cues, voice, rate, revision, fit_pauses: fitPauses }),
    }),
  extendExport: (job: string, version: string, revision: number) =>
    apiJson<{ job_id: string }>(`/api/${job}/exports/${version}/extend?revision=${revision}`, { method: "POST" }),
  jobStatus: (jobId: string) => apiJson<JobProgress>(`/api/jobs/${jobId}`),
  cancelJob: (jobId: string) => apiJson<JobProgress>(`/api/jobs/${jobId}/cancel`, { method: "POST" }),
  uploadWithProgress: (
    file: File,
    params: { mode: string; stt: string; tts: string; ocr: string; title: string },
    onProgress: (percent: number) => void,
    onXhrReady?: (xhr: XMLHttpRequest) => void
  ): Promise<{ job_id: string; project_id: string; status: string }> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      onXhrReady?.(xhr);
      const q = new URLSearchParams(params);
      xhr.open("POST", `/api/jobs/analyze?${q.toString()}`);
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable && ev.total > 0) {
          onProgress(Math.round((ev.loaded / ev.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(JSON.parse(xhr.responseText));
          } catch {
            reject(new Error("Invalid server response."));
          }
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(typeof err?.detail === "string" ? err.detail : `Upload failed (${xhr.status}).`));
          } catch {
            reject(new Error(`Upload failed (${xhr.status}).`));
          }
        }
      };
      xhr.onerror = () => reject(new Error("Network error during upload."));
      xhr.onabort = () => reject(new Error("Upload cancelled."));
      xhr.send(file);
    }),
};

export function formatStamp(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "00:00.0";
  const clamped = Math.max(0, seconds);
  const ms = Math.round(clamped * 1000);
  const mins = Math.floor(ms / 60000);
  const secs = Math.floor(ms / 1000) % 60;
  const tenths = Math.floor(ms / 100) % 10;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}.${tenths}`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}
