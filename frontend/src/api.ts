import type { AppConfig, BrowserLaunchResponse, CompanyRecord, JobCreate, JobSnapshot } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE ?? "";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    throw new Error(body.detail ?? "Ошибка запроса");
  }
  return response.json() as Promise<T>;
}

export const api = {
  config: () => request<AppConfig>("/api/ui/config"),
  categories: () => request<string[]>("/api/ui/categories"),
  openBrowser: () => request<BrowserLaunchResponse>("/api/ui/browser/open", { method: "POST" }),
  createJob: (payload: JobCreate) =>
    request<JobSnapshot>("/api/ui/jobs", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listJobs: () => request<JobSnapshot[]>("/api/ui/jobs"),
  getJob: (id: string) => request<JobSnapshot>(`/api/ui/jobs/${id}`),
  pauseJob: (id: string) => request<JobSnapshot>(`/api/ui/jobs/${id}/pause`, { method: "POST" }),
  resumeJob: (id: string) => request<JobSnapshot>(`/api/ui/jobs/${id}/resume`, { method: "POST" }),
  cancelJob: (id: string) => request<JobSnapshot>(`/api/ui/jobs/${id}/cancel`, { method: "POST" }),
  results: (id: string) => request<CompanyRecord[]>(`/api/ui/jobs/${id}/results`),
  exportUrl: (id: string) => `${API_BASE}/api/ui/jobs/${id}/export.xlsx`,
};
