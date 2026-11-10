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
  ) {
    super(message);
  }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: body === undefined ? "GET" : "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  if (!res.ok) {
    let message = "Unbekannter Fehler";
    try {
      const data = await res.json();
      if (typeof data.detail === "string") message = data.detail;
      else if (Array.isArray(data.detail)) message = "Eingaben prüfen";
    } catch {
      /* no JSON body */
    }
    throw new ApiError(res.status, message);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export const post = <T>(path: string, body: unknown = {}) => api<T>(path, body);
