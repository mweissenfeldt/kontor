import { startAuthentication, startRegistration } from "@simplewebauthn/browser";

import { post, type Session } from "./api";

function friendly(err: unknown): Error {
  if (err instanceof Error && err.name === "NotAllowedError") {
    return new Error("Passkey-Abfrage abgebrochen oder abgelaufen.");
  }
  return err instanceof Error ? err : new Error(String(err));
}

export async function loginWithPasskey(): Promise<Session> {
  const optionsJSON = await post<Parameters<typeof startAuthentication>[0]["optionsJSON"]>(
    "/auth/passkey/login/options",
  );
  try {
    const credential = await startAuthentication({ optionsJSON });
    return await post<Session>("/auth/passkey/login/verify", { credential });
  } catch (err) {
    throw friendly(err);
  }
}

export async function registerPasskey(name: string): Promise<Session> {
  const optionsJSON = await post<Parameters<typeof startRegistration>[0]["optionsJSON"]>(
    "/auth/passkey/register/options",
  );
  try {
    const credential = await startRegistration({ optionsJSON });
    return await post<Session>("/auth/passkey/register/verify", { credential, name });
  } catch (err) {
    throw friendly(err);
  }
}
