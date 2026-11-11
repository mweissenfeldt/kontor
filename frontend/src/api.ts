export type SessionState = "pending_2fa" | "enroll_2fa" | "active";

export interface Session {
  state: SessionState;
  user: { id: string; email: string; name: string; role: "admin" | "member" | "restricted" };
  has_totp: boolean;
  passkey_count: number;
  recovery_codes: string[] | null;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

type Method = "GET" | "POST" | "PUT" | "DELETE";

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const isForm = body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    method,
    headers:
      body === undefined
        ? {}
        : isForm
          ? { "X-Requested-With": "kontor" }
          : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    credentials: "same-origin",
  });
  if (!res.ok) throw await apiError(res);
  return res.status === 204 ? (undefined as T) : res.json();
}

/** POST that answers with a file (e.g. a generated PDF). */
export async function postForFile(path: string, body: unknown): Promise<Blob> {
  const res = await fetch(`/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    credentials: "same-origin",
  });
  if (!res.ok) throw await apiError(res);
  return res.blob();
}

async function apiError(res: Response): Promise<ApiError> {
  {
    let message = "Unbekannter Fehler";
    let fields: Record<string, string> = {};
    try {
      const { detail } = await res.json();
      if (typeof detail === "string") message = detail;
      else if (detail && typeof detail.message === "string") {
        message = detail.message;
        fields = detail.fields ?? {};
      } else if (Array.isArray(detail)) {
        message = "Eingaben prüfen";
        for (const err of detail) fields[String(err.loc?.at(-1))] = err.msg;
      }
    } catch {
      /* no JSON body */
    }
    return new ApiError(res.status, message, fields);
  }
}

export const api = <T>(path: string, body?: unknown) =>
  request<T>(body === undefined ? "GET" : "POST", path, body);
export const post = <T>(path: string, body: unknown = {}) => request<T>("POST", path, body);
export const put = <T>(path: string, body: unknown) => request<T>("PUT", path, body);
export const del = (path: string) => request<void>("DELETE", path);
export const upload = <T>(path: string, form: FormData) => request<T>("POST", path, form);
