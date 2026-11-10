import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Check, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { put } from "../api";
import { PageTitle } from "../components/Layout";
import { daysPhrase } from "../components/TrafficLight";
import { EmptyState, ErrorText } from "../components/ui";
import { useDeadlines } from "../queries";
import { DEADLINE_KIND_LABELS, type DeadlineItem } from "../types";

function daysUntil(date: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((new Date(`${date}T00:00:00`).getTime() - today.getTime()) / 86_400_000);
}

function urgency(days: number): string {
  if (days < 0) return "bg-unknown";
  if (days < 30) return "bg-urgent";
  if (days < 90) return "bg-soon";
  return "bg-ok";
}

export function DeadlinesPage() {
  const client = useQueryClient();
  const [showDone, setShowDone] = useState(false);
  const deadlines = useDeadlines(showDone ? "done" : "open");
  const setStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => put(`/deadlines/${id}`, { status }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["deadlines"] });
      client.invalidateQueries({ queryKey: ["contracts"] });
    },
  });

  const byMonth = new Map<string, DeadlineItem[]>();
  for (const d of deadlines.data ?? []) {
    const key = new Date(`${d.due_date}T00:00:00`).toLocaleDateString("de-DE", {
      month: "long",
      year: "numeric",
    });
    byMonth.set(key, [...(byMonth.get(key) ?? []), d]);
  }

  return (
    <>
      <PageTitle
        description="Kündigungsfristen und weitere Termine aller Verträge, nach Monat."
        action={
          <div className="flex rounded-full border border-line bg-surface p-1 text-sm">
            {[
              { done: false, label: "Offen" },
              { done: true, label: "Erledigt" },
            ].map((o) => (
              <button
                key={o.label}
                onClick={() => setShowDone(o.done)}
                className={`rounded-full px-3.5 py-1 ${showDone === o.done ? "bg-ink text-white" : "text-muted"}`}
              >
                {o.label}
              </button>
            ))}
          </div>
        }
      >
        Termine
      </PageTitle>
      <ErrorText error={deadlines.error ?? setStatus.error} />

      {!deadlines.isPending && byMonth.size === 0 ? (
        <EmptyState icon={CalendarDays} title={showDone ? "Noch nichts erledigt" : "Keine offenen Termine"}>
          {showDone
            ? "Erledigte Termine erscheinen hier."
            : "Termine entstehen, sobald bei Verträgen Beginn und Kündigungsfrist erfasst sind, oder wenn du am Vertrag einen Termin einträgst."}
        </EmptyState>
      ) : (
        <div className="space-y-8">
          {[...byMonth.entries()].map(([month, items]) => (
            <section key={month}>
              <h2 className="mb-3 text-[17px] font-semibold tracking-tight">{month}</h2>
              <ul className="divide-y divide-line overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface">
                {items.map((d) => {
                  const days = daysUntil(d.due_date);
                  const date = new Date(`${d.due_date}T00:00:00`);
                  return (
                    <li key={d.id} className="flex items-center gap-4 px-5 py-3.5">
                      <span className="w-12 shrink-0 text-center">
                        <span className="tabular block text-xl leading-none font-semibold">{date.getDate()}</span>
                        <span className="block text-xs text-muted">
                          {date.toLocaleDateString("de-DE", { weekday: "short" })}
                        </span>
                      </span>
                      <span className={`h-9 w-1 shrink-0 rounded-full ${showDone ? "bg-ok" : urgency(days)}`} />
                      <span className="min-w-0 flex-1">
                        <Link to={`/vertraege/${d.contract_id}`} className="block truncate font-medium hover:text-accent-ink">
                          {d.contract_title}
                        </Link>
                        <span className="block truncate text-sm text-muted">
                          {DEADLINE_KIND_LABELS[d.kind]}
                          {d.kind === "cancellation" && " – letzter Tag für die Kündigung"}
                          {d.rule && d.kind !== "cancellation" && `: ${d.rule}`}
                        </span>
                      </span>
                      {!showDone && <span className="hidden text-sm text-muted sm:block">{daysPhrase(days)}</span>}
                      {d.can_edit && (
                        <button
                          onClick={() => setStatus.mutate({ id: d.id, status: showDone ? "open" : "done" })}
                          title={showDone ? "Wieder öffnen" : "Erledigt"}
                          aria-label={showDone ? "Wieder öffnen" : "Als erledigt markieren"}
                          className="rounded-full border border-line p-2 text-muted hover:border-ok hover:text-ok"
                        >
                          {showDone ? <X className="h-4 w-4" /> : <Check className="h-4 w-4" />}
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      )}
    </>
  );
}
