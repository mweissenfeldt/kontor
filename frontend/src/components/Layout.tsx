import { useMutation } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";

import { post, type Session } from "../api";
import { useSetSession } from "../session";

const NAV = [
  { to: "/", label: "Übersicht", end: true },
  { to: "/vertraege", label: "Verträge" },
  { to: "/stammdaten", label: "Stammdaten" },
  { to: "/wallos", label: "Wallos-Abgleich" },
];

export function Layout({ session, children }: { session: Session; children: ReactNode }) {
  const setSession = useSetSession();
  const logout = useMutation({
    mutationFn: () => post("/auth/logout"),
    onSettled: () => setSession(null),
  });

  return (
    <div className="min-h-dvh">
      <header className="border-b border-line bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <div className="flex items-center gap-2">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            <span className="font-semibold tracking-tight">Kontor</span>
          </div>
          <nav className="order-last flex w-full gap-4 overflow-x-auto text-sm sm:order-none sm:w-auto">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `whitespace-nowrap border-b-2 pb-0.5 ${
                    isActive ? "border-brass font-medium" : "border-transparent text-ink-soft"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4 text-sm">
            <span className="hidden text-ink-soft md:inline">{session.user.name}</span>
            <button className="underline underline-offset-2" onClick={() => logout.mutate()}>
              Abmelden
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">{children}</main>
    </div>
  );
}

export function PageTitle({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-2xl font-semibold">{children}</h1>
      {action}
    </div>
  );
}

export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-white p-5">
      {title && <h2 className="mb-4 font-semibold">{title}</h2>}
      {children}
    </section>
  );
}
