import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { post, type Session } from "../api";
import { AuthCard, Button, ErrorText, Field } from "../components/ui";
import { registerPasskey } from "../passkey";
import { useSetSession } from "../session";

interface TotpSetup {
  uri: string;
  qr_svg: string;
}

/** First login: a second factor is mandatory before the app opens. */
export function EnrollPage({ session }: { session: Session }) {
  const setSession = useSetSession();
  const [done, setDone] = useState<Session | null>(null);
  const [totp, setTotp] = useState<TotpSetup | null>(null);
  const [code, setCode] = useState("");

  const passkey = useMutation({
    mutationFn: () => registerPasskey(defaultPasskeyName()),
    onSuccess: setDone,
  });
  const startTotp = useMutation({
    mutationFn: () => post<TotpSetup>("/auth/totp/setup"),
    onSuccess: setTotp,
  });
  const confirmTotp = useMutation({
    mutationFn: () => post<Session>("/auth/totp/confirm", { code }),
    onSuccess: setDone,
  });

  if (done?.recovery_codes) {
    return <RecoveryCodes codes={done.recovery_codes} onConfirm={() => setSession(done)} />;
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    confirmTotp.mutate();
  }

  return (
    <AuthCard title="Zweiten Faktor einrichten">
      <p className="mb-5 text-sm text-muted">
        Hallo {session.user.name}. Kontor schützt jedes Konto mit einem zweiten Faktor. Am
        einfachsten ist ein Passkey mit Face ID oder Touch ID.
      </p>
      <ErrorText error={passkey.error ?? startTotp.error ?? confirmTotp.error} />

      {!totp ? (
        <div className="space-y-3">
          <Button block onClick={() => passkey.mutate()} disabled={passkey.isPending}>
            Passkey einrichten
          </Button>
          <Button block variant="secondary" onClick={() => startTotp.mutate()}>
            Authenticator-App verwenden
          </Button>
        </div>
      ) : (
        <form onSubmit={submit}>
          <p className="mb-3 text-sm text-muted">
            QR-Code mit der Authenticator-App scannen und den angezeigten Code eingeben.
          </p>
          <div
            className="mb-4 flex justify-center [&>img]:h-48 [&>img]:w-48"
            dangerouslySetInnerHTML={{ __html: totp.qr_svg }}
          />
          <Field
            label="Code"
            inputMode="numeric"
            autoComplete="one-time-code"
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <Button block type="submit" disabled={confirmTotp.isPending}>
            Bestätigen
          </Button>
        </form>
      )}
    </AuthCard>
  );
}

function defaultPasskeyName() {
  const ua = navigator.userAgent;
  if (/iPhone/.test(ua)) return "iPhone";
  if (/iPad/.test(ua)) return "iPad";
  if (/Mac/.test(ua)) return "Mac";
  if (/Android/.test(ua)) return "Android";
  return "Passkey";
}

function RecoveryCodes({ codes, onConfirm }: { codes: string[]; onConfirm: () => void }) {
  const [saved, setSaved] = useState(false);
  return (
    <AuthCard title="Wiederherstellungscodes">
      <p className="mb-4 text-sm text-muted">
        Diese Codes werden nur jetzt angezeigt. Jeder funktioniert einmal, falls Passkey oder App
        nicht verfügbar sind. Bitte im Notfallordner ablegen.
      </p>
      <ol className="mb-4 grid grid-cols-2 gap-2 rounded-lg bg-canvas p-3 font-mono text-sm">
        {codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ol>
      <Button block
        variant="secondary"
        className="mb-4"
        onClick={() => navigator.clipboard.writeText(codes.join("\n"))}
      >
        Kopieren
      </Button>
      <label className="mb-4 flex items-center gap-2 text-sm">
        <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
        Ich habe die Codes sicher abgelegt.
      </label>
      <Button block disabled={!saved} onClick={onConfirm}>
        Weiter zu Kontor
      </Button>
    </AuthCard>
  );
}
