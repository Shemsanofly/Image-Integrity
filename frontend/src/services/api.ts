import type {
  ApiErrorBody,
  AttackCatalog,
  Experiment,
  ExperimentList,
  Health,
  ImageDetail,
  ImageList,
  ImageRegistration,
  ImageVersion,
  PublicKey,
  ReferenceCheck,
  Summary,
  SystemInfo,
  Verification,
  VerificationList,
  WhoAmI,
} from "../types/api";

export const TOKEN_STORAGE_KEY = "iis.apiToken";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function readToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function saveToken(token: string | null): void {
  try {
    if (token) window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    /* storage unavailable (private mode): token cannot be remembered */
  }
}

function query(params: Record<string, string | number | undefined | null>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

function isApiErrorBody(value: unknown): value is ApiErrorBody {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const err = (value as { error: unknown }).error;
  return typeof err === "object" && err !== null && "code" in err && "message" in err;
}

export async function parseError(response: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    /* non-JSON error body */
  }
  if (isApiErrorBody(body)) {
    return new ApiError(response.status, body.error.code, body.error.message, body.error.details ?? {});
  }
  return new ApiError(response.status, "http_error", `Request failed with status ${response.status}.`);
}

async function rawRequest(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  const token = readToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(path, { ...init, headers });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the backend. Is the API server running?");
  }
  if (!response.ok) throw await parseError(response);
  return response;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await rawRequest(path, init);
  return (await response.json()) as T;
}

function postJson<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
}

/** Fetch a protected file (image, report, CSV) with the stored bearer token. */
export async function fetchBlob(path: string): Promise<Blob> {
  const response = await rawRequest(path);
  return response.blob();
}

/** Trigger a browser download of a protected file. */
export async function downloadAuthorized(path: string, filename: string): Promise<void> {
  const url = URL.createObjectURL(await fetchBlob(path));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** Open a protected document (e.g. a printable report) in a new tab. */
export async function openAuthorized(path: string): Promise<void> {
  if (!readToken()) {
    window.open(path, "_blank", "noopener");
    return;
  }
  const tab = window.open("", "_blank");
  const url = URL.createObjectURL(await fetchBlob(path));
  if (tab) tab.location.href = url;
  else window.location.href = url;
}

export const api = {
  health: () => request<Health>("/api/health"),
  whoami: () => request<WhoAmI>("/api/auth/whoami"),
  publicKey: () => request<PublicKey>("/api/keys/public"),
  listImages: (limit = 50, offset = 0) =>
    request<ImageList>(`/api/images?limit=${limit}&offset=${offset}`),
  getImage: (id: string) => request<ImageDetail>(`/api/images/${encodeURIComponent(id)}`),
  getImageVersions: (id: string) =>
    request<ImageVersion[]>(`/api/images/${encodeURIComponent(id)}/versions`),
  imageContentUrl: (id: string) => `/api/images/${encodeURIComponent(id)}/content`,
  registerImage: (file: File) => {
    const form = new FormData();
    form.append("file", file, file.name);
    return request<ImageRegistration>("/api/images/register", { method: "POST", body: form });
  },

  // offensive module
  attackCatalog: () => request<AttackCatalog>("/api/attacks"),
  runAttack: (category: string, imageId: string, operation: string, parameters: Record<string, unknown>) =>
    postJson<Experiment>(`/api/attacks/${encodeURIComponent(category)}`, { image_id: imageId, operation, parameters }),
  listExperiments: (params: { image_id?: string; attack_type?: string; execution_status?: string; limit?: number; offset?: number } = {}) =>
    request<ExperimentList>(`/api/attacks/experiments${query(params)}`),
  getExperiment: (id: string) => request<Experiment>(`/api/attacks/experiments/${encodeURIComponent(id)}`),
  /** Download an experiment's output as a File, ready to be submitted for verification. */
  experimentOutputFile: async (experiment: Experiment): Promise<File> => {
    if (!experiment.output) throw new ApiError(404, "not_found", "This experiment produced no output file.");
    const response = await rawRequest(experiment.output.download_url);
    const blob = await response.blob();
    const ext = (experiment.output.image_format ?? "bin").toLowerCase().replace("jpeg", "jpg");
    return new File([blob], `experiment-${experiment.id.slice(0, 8)}.${ext}`, { type: blob.type });
  },

  // defensive module
  verifyImage: (file: File, referenceImageId?: string | null, useLabRecords = false) => {
    const form = new FormData();
    form.append("file", file, file.name);
    if (referenceImageId) form.append("reference_image_id", referenceImageId);
    form.append("use_lab_records", useLabRecords ? "true" : "false");
    return request<Verification>("/api/integrity/verify", { method: "POST", body: form });
  },
  listVerifications: (params: { classification?: string; reference_image_id?: string; limit?: number; offset?: number } = {}) =>
    request<VerificationList>(`/api/integrity/records${query(params)}`),
  getVerification: (id: string) => request<Verification>(`/api/integrity/records/${encodeURIComponent(id)}`),
  verifyReference: (imageId: string) =>
    request<ReferenceCheck>(`/api/integrity/verify-reference/${encodeURIComponent(imageId)}`, { method: "POST" }),

  // reports & system
  summary: (scope: "all" | "attacks" | "defense" = "all") => request<Summary>(`/api/reports/summary${query({ scope })}`),
  systemInfo: () => request<SystemInfo>("/api/system/info"),
  reportUrl: (kind: "experiments" | "verification", id: string, format: "html" | "json", download = false) =>
    `/api/reports/${kind}/${encodeURIComponent(id)}${query({ format, download: download ? "true" : undefined })}`,
  exportUrl: (kind: "experiments" | "verifications") => `/api/reports/export/${kind}.csv`,
};
