import type { ListResult } from "./types";

let csrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function errorMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { loc?: unknown[]; msg?: string };
      const field = Array.isArray(first?.loc) ? first.loc.slice(-1).join(".") : "";
      return first?.msg ? `${field}: ${first.msg}` : fallback;
    }
  }
  return fallback;
}

async function parseJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  if (init.body && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (UNSAFE.has(method) && csrfToken) {
    headers.set("X-CSRF-Token", csrfToken);
  }
  const response = await fetch(`/api${path}`, {
    ...init,
    method,
    headers,
    credentials: "include",
  });
  const body = await parseJson(response);
  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(body, `Request failed (${response.status})`));
  }
  return body as T;
}

export async function apiList<T>(path: string): Promise<ListResult<T>> {
  const method = "GET";
  const response = await fetch(`/api${path}`, { method, credentials: "include" });
  const body = await parseJson(response);
  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(body, `Request failed (${response.status})`));
  }
  const totalHeader = response.headers.get("X-Total-Count");
  const items = Array.isArray(body) ? (body as T[]) : [];
  return { items, total: totalHeader ? Number(totalHeader) : items.length };
}

export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const headers = new Headers();
  if (csrfToken) headers.set("X-CSRF-Token", csrfToken);
  const response = await fetch(`/api${path}`, {
    method: "POST",
    body: formData,
    headers,
    credentials: "include",
  });
  const body = await parseJson(response);
  if (!response.ok) {
    throw new ApiError(response.status, errorMessage(body, `Upload failed (${response.status})`));
  }
  return body as T;
}

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") {
      search.set(key, String(value));
    }
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}
