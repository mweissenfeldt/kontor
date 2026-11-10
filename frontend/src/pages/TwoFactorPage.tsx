import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { post, type Session } from "../api";
import { AuthCard, Button, ErrorText, Field } from "../components/ui";
import { loginWithPasskey } from "../passkey";
import { useSetSession } from "../session";

export function TwoFactorPage({ session }: { session: Session }) {
  const setSession = useSetSession();
  const [mode, setMode] = useState<"totp" | "recovery">("totp");
  const [code, setCode] = useState("");

  const passkey = useMutation({ mutationFn: loginWithPasskey, onSuccess: setSession });
  const verify = useMutation({
    mutationFn: () =>
      post<Session>(mode === "totp" ? "/auth/totp/verify" : "/auth/recovery/verify", { code }),
    onSuccess: setSession,
  });
  const logout = useMutation({
    mutationFn: () => post("/auth/logout"),
    onSettled: () => setSession(null),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    verify.mutate();
  }

  return (
    <AuthCard title="Zweiter Faktor">
      <p className="mb-5 text-sm text-ink-soft">Angemeldet als {session.user.email}</p>
      <ErrorText error={passkey.error ?? verify.error} />

      {session.passkey_count > 0 && (
        <>
          <Button onClick={() => passkey.mutate()} disabled={passkey.isPending}>
            Mit Passkey bestätigen
          </Button>
          <div className="my-5 flex items-center gap-3 text-xs text-ink-soft">
            <span className="h-px flex-1 bg-line" /> oder <span className="h-px flex-1 bg-line" />
          </div>
        </>
      )}

      {(session.has_totp || mode === "recovery") && (
        <form onSubmit={submit}>
          <Field
            label={mode === "totp" ? "Code aus der Authenticator-App" : "Wiederherstellungscode"}
            inputMode={mode === "totp" ? "numeric" : "text"}
            autoComplete="one-time-code"
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <Button type="submit" variant={session.passkey_count > 0 ? "secondary" : "primary"}>
            Bestätigen
          </Button>
        </form>
      )}

      <div className="mt-5 flex justify-between">
        <Button
          variant="link"
          onClick={() => {
            setMode(mode === "totp" ? "recovery" : "totp");
            setCode("");
          }}
        >
          {mode === "totp" ? "Wiederherstellungscode verwenden" : "Zurück"}
        </Button>
        <Button variant="link" onClick={() => logout.mutate()}>
          Abbrechen
        </Button>
      </div>
    </AuthCard>
  );
}
