import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { post, type Session } from "../api";
import { AuthCard, Button, ErrorText, Field } from "../components/ui";
import { useSetSession } from "../session";

export function LoginPage() {
  const setSession = useSetSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => post<Session>("/auth/login", { email, password }),
    onSuccess: setSession,
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    login.mutate();
  }

  return (
    <AuthCard title="Anmelden" description="Mit E-Mail und Passwort, danach mit Passkey oder Code bestätigen.">
      <form onSubmit={submit}>
        <ErrorText error={login.error} />
        <Field
          label="E-Mail"
          type="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          label="Passwort"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <Button block type="submit" disabled={login.isPending}>
          {login.isPending ? "Prüft …" : "Weiter"}
        </Button>
      </form>
    </AuthCard>
  );
}
