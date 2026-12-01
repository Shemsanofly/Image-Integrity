import type {
  ApiErrorBody,
  Health,
  ImageDetail,
  ImageList,
  ImageRegistration,
  ImageVersion,
  PublicKey,
} from "../types/api";

const TOKEN_STORAGE_KEY = "iis.apiToken";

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

function readToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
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
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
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
};
