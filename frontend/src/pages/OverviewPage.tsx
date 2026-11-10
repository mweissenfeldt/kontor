import { useMutation } from "@tanstack/react-query";

import { post, type Session } from "../api";
import { useSetSession } from "../session";

const COLUMNS = [
  { title: "Jetzt handeln", hint: "Frist in weniger als 30 Tagen" },
  { title: "Demnächst", hint: "Frist in weniger als 90 Tagen" },
  { title: "Pflege", hint: "Daten oder Dokument fehlen" },
];

/** Placeholder for the start page (phase 3). */
export function OverviewPage({ session }: { session: Session }) {
  const setSession = useSetSession();
  const logout = useMutation({
    mutationFn: () => post("/auth/logout"),
    onSettled: () => setSession(null),
  });

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-2">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            <span className="font-semibold tracking-tight">Kontor</span>
          </div>
          <div className="flex items-center gap-4 text-sm">
            <span className="hidden text-ink-soft sm:inline">{session.user.name}</span>
            <button className="underline underline-offset-2" onClick={() => logout.mutate()}>
              Abmelden
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">
        <h1 className="mb-6 text-2xl font-semibold">Übersicht</h1>
        <div className="grid gap-4 md:grid-cols-3">
          {COLUMNS.map((col) => (
            <section key={col.title} className="rounded-xl border border-line bg-white p-5">
              <h2 className="font-semibold">{col.title}</h2>
              <p className="mb-4 text-sm text-ink-soft">{col.hint}</p>
              <p className="text-sm text-ink-soft">Noch keine Verträge erfasst.</p>
            </section>
          ))}
        </div>
      </main>
    </div>
  );
}
