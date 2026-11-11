import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, FilePlus2, History, PiggyBank, RefreshCw, Wrench } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { post, type Session } from "../api";
import { Card, PageTitle } from "../components/Layout";
import { daysPhrase, LIGHT, TrafficLight } from "../components/TrafficLight";
import { EmptyState } from "../components/ui";
import { useActivity, useAreaLabel, useContracts, useIntegrationStatus, useOptimizations } from "../queries";
import { careReason, type Contract, FIELD_LABELS, formatDate, formatDateTime, formatMoney } from "../types";
import { IntakeHint } from "./IntakePage";
import { WelcomeCard } from "../help/WelcomeCard";

const DAY = 86_400_000;
const HORIZON_DAYS = 365;

function greeting(): string {
  const hour = new Date().getHours();
  if (hour < 11) return "Guten Morgen";
  if (hour < 18) return "Guten Tag";
  return "Guten Abend";
}

export function OverviewPage({ session }: { session: Session }) {
  const { data: contracts = [], isPending } = useContracts();
  const running = contracts.filter((c) => c.status === "active" || c.status === "cancelled");
  const upcoming = running
    .filter((c) => c.deadline.traffic_light === "red" || c.deadline.traffic_light === "yellow")
    .sort((a, b) => (a.deadline.days_left ?? 0) - (b.deadline.days_left ?? 0));
  const care = running
    .map((c) => ({ contract: c, reason: careReason(c) }))
    .filter((x): x is { contract: Contract; reason: string } => x.reason !== null);
  const monthly = running.reduce((sum, c) => sum + Number(c.monthly_cost ?? 0), 0);
  const firstName = session.user.name.split(" ")[0];
  const integrations = useIntegrationStatus();
  const failedSync = integrations.data?.failed_jobs.length ?? 0;

  if (!isPending && contracts.length === 0) {
    return (
      <>
        <PageTitle description="Hier siehst du, welche Verträge bald eine Entscheidung brauchen und was sie kosten.">
          {greeting()}, {firstName}
        </PageTitle>
        <WelcomeCard userId={session.user.id} firstName={firstName} />
        <EmptyState icon={FilePlus2} title="Noch keine Verträge erfasst">
          Am schnellsten geht es mit dem{" "}
          <Link to="/wallos" className="text-accent-ink underline underline-offset-4">
            Wallos-Import
          </Link>
          . Einzelne Verträge legst du unter{" "}
          <Link to="/vertraege/neu" className="text-accent-ink underline underline-offset-4">
            Neuer Vertrag
          </Link>{" "}
          an.
        </EmptyState>
      </>
    );
  }

  const summary =
    upcoming.length === 0
      ? "In den nächsten 90 Tagen läuft keine Kündigungsfrist ab."
      : `${upcoming.length} ${upcoming.length === 1 ? "Vertrag braucht" : "Verträge brauchen"} in den nächsten 90 Tagen eine Entscheidung.`;

  return (
    <>
      <PageTitle description={summary}>
        {greeting()}, {firstName}
      </PageTitle>
      <WelcomeCard userId={session.user.id} firstName={firstName} />

      <section className="mb-6 grid grid-cols-3 divide-x divide-line overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface">
        <Figure label="Laufende Verträge" value={String(running.length)} />
        <Figure label="pro Monat" value={formatMoney(monthly)} />
        <Figure label="pro Jahr" value={formatMoney(monthly * 12)} />
      </section>

      <Timeline contracts={running} />

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card
          title="Fristen"
          description="Kündigungstage in den nächsten 90 Tagen"
          action={<CalendarClock className="h-5 w-5 text-muted" strokeWidth={1.75} />}
        >
          {upcoming.length === 0 ? (
            <p className="text-sm text-muted">Alles ruhig. Nichts zu entscheiden.</p>
          ) : (
            <ul className="-mx-2">
              {upcoming.map((c) => (
                <li key={c.id}>
                  <Link
                    to={`/vertraege/${c.id}`}
                    className="flex items-center gap-3 rounded-[var(--radius-control)] px-2 py-2.5 hover:bg-canvas"
                  >
                    <TrafficLight light={c.deadline.traffic_light} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium">{c.title}</span>
                      <span className="block text-sm text-muted">
                        kündigen bis {formatDate(c.deadline.last_cancellation_day)},{" "}
                        {daysPhrase(c.deadline.days_left)}
                      </span>
                    </span>
                    {c.cost_of_inaction && (
                      <span className="hidden text-right text-sm sm:block">
                        <span className="tabular block font-medium">
                          {formatMoney(c.cost_of_inaction)}
                        </span>
                        <span className="block text-xs text-muted">bei Verlängerung</span>
                      </span>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Pflege"
          description="Hier fehlen Angaben für Fristen, Kosten oder Zahlungstermine"
          action={<Wrench className="h-5 w-5 text-muted" strokeWidth={1.75} />}
        >
          {failedSync > 0 && (
            <p className="mb-3 rounded-[var(--radius-control)] bg-urgent-soft px-3 py-2 text-sm text-urgent">
              {failedSync} Abgleich{failedSync === 1 ? "" : "e"} mit Radicale oder Paperless
              {failedSync === 1 ? " hängt" : " hängen"}; Kontor versucht es weiter.
              {" "}
              {integrations.data?.failed_jobs[0]?.last_error && `Letzter Fehler: ${integrations.data.failed_jobs[0].last_error}`}
            </p>
          )}
          <IntakeHint
            enabled={
              session.user.role !== "restricted" &&
              !!integrations.data?.paperless &&
              (integrations.data?.models.length ?? 0) > 0
            }
          />
          {care.length === 0 ? (
            <p className="text-sm text-muted">Alle Verträge sind vollständig.</p>
          ) : (
            <ul className="-mx-2">
              {care.slice(0, 8).map(({ contract: c, reason }) => (
                <li key={c.id}>
                  <Link
                    to={`/vertraege/${c.id}`}
                    className="flex items-center justify-between gap-3 rounded-[var(--radius-control)] px-2 py-2 hover:bg-canvas"
                  >
                    <span className="min-w-0 truncate">{c.title}</span>
                    <span className="shrink-0 text-xs text-muted">{reason}</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {care.length > 8 && (
            <Link
              to="/vertraege?pflege=1"
              className="mt-3 inline-block text-sm font-medium text-accent-ink hover:underline"
            >
              Alle {care.length} anzeigen
            </Link>
          )}
        </Card>
      </div>

      <Savings />

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <AreaCosts contracts={running} total={monthly} />
        <Activity />
      </div>

      {contracts.length > 0 && contracts.length < 3 && (
        <p className="mt-8 flex items-center gap-2 text-sm text-muted">
          <RefreshCw className="h-4 w-4" strokeWidth={1.75} />
          Weitere Abos aus Wallos übernimmst du im{" "}
          <Link to="/wallos" className="text-accent-ink underline underline-offset-4">
            Wallos-Import
          </Link>
          .
        </p>
      )}
    </>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <Link to="/vertraege" className="block px-4 py-4 hover:bg-canvas md:px-6 md:py-5">
      <p className="tabular text-xl font-semibold tracking-tight md:text-[28px]">{value}</p>
      <p className="mt-0.5 text-xs text-muted md:text-sm">{label}</p>
    </Link>
  );
}

/** The next twelve months as a band; every dot is a last cancellation day. */
function Timeline({ contracts }: { contracts: Contract[] }) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const points = contracts
    .filter((c) => c.deadline.days_left !== null && c.deadline.days_left <= HORIZON_DAYS)
    .map((c) => ({ contract: c, offset: (c.deadline.days_left ?? 0) / HORIZON_DAYS }));
  const months = Array.from({ length: 12 }, (_, i) => {
    const date = new Date(today.getFullYear(), today.getMonth() + i + 1, 1);
    return {
      offset: (date.getTime() - today.getTime()) / DAY / HORIZON_DAYS,
      label: date.toLocaleDateString("de-DE", { month: "short" }).replace(".", ""),
      year: date.getMonth() === 0 ? date.getFullYear() : null,
    };
  });

  return (
    <section className="rounded-[var(--radius-panel)] border border-line bg-surface p-5 md:p-6">
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[17px] font-semibold tracking-tight">Die nächsten zwölf Monate</h2>
        <div className="flex gap-3 text-xs text-muted">
          {(["red", "yellow", "green"] as const).map((l) => (
            <span key={l} className="flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${LIGHT[l].dot}`} />
              {LIGHT[l].label}
            </span>
          ))}
        </div>
      </div>
      <div className="overflow-x-auto pb-1">
        <div className="relative h-24 min-w-[640px]">
          {/* 30- and 90-day zones */}
          <div
            className="absolute inset-y-6 left-0 rounded-l-full bg-urgent-soft"
            style={{ width: `${(30 / HORIZON_DAYS) * 100}%` }}
          />
          <div
            className="absolute inset-y-6 bg-soon-soft"
            style={{
              left: `${(30 / HORIZON_DAYS) * 100}%`,
              width: `${(60 / HORIZON_DAYS) * 100}%`,
            }}
          />
          <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
          {months.map((m) => (
            <div
              key={m.offset}
              className="absolute bottom-0 -translate-x-1/2 text-[11px] text-muted"
              style={{ left: `${m.offset * 100}%` }}
            >
              {m.label}
              {m.year && <span className="ml-0.5 font-medium text-ink">{m.year}</span>}
            </div>
          ))}
          <div className="absolute top-0 left-0 text-[11px] font-medium">heute</div>
          {points.map(({ contract: c, offset }) => (
            <Link
              key={c.id}
              to={`/vertraege/${c.id}`}
              title={`${c.title}: kündigen bis ${formatDate(c.deadline.last_cancellation_day)}`}
              className={`absolute top-1/2 h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-surface transition-transform hover:scale-150 ${LIGHT[c.deadline.traffic_light].dot}`}
              style={{ left: `${Math.max(offset, 0.005) * 100}%` }}
            />
          ))}
        </div>
      </div>
      {points.length === 0 && (
        <p className="mt-2 text-sm text-muted">
          Sobald Vertragsbeginn und Kündigungsfrist erfasst sind, erscheinen hier die
          Kündigungstage.
        </p>
      )}
    </section>
  );
}

function AreaCosts({ contracts, total }: { contracts: Contract[]; total: number }) {
  const areaLabel = useAreaLabel();
  const rows = new Map<string, { label: string; value: number }>();
  for (const c of contracts) {
    const key = c.area ?? "none";
    const row = rows.get(key) ?? { label: areaLabel(c.area), value: 0 };
    row.value += Number(c.monthly_cost ?? 0);
    rows.set(key, row);
  }
  const sorted = [...rows.entries()].filter(([, r]) => r.value > 0).sort((a, b) => b[1].value - a[1].value);
  const max = Math.max(...sorted.map(([, r]) => r.value), 1);
  return (
    <Card
      title="Kosten nach Bereich"
      description="pro Monat · anklicken zeigt die Verträge"
      action={
        <Link to="/kosten" className="text-sm font-medium text-accent-ink hover:underline">
          Details
        </Link>
      }
    >
      {sorted.length === 0 ? (
        <p className="text-sm text-muted">Noch keine Preise erfasst.</p>
      ) : (
        <ul className="-mx-2 space-y-0.5">
          {sorted.map(([key, { label, value }]) => (
            <li key={key}>
              <Link
                to={`/vertraege?area=${key}`}
                className="grid grid-cols-[7.5rem_1fr_auto] items-center gap-3 rounded-[var(--radius-control)] px-2 py-1.5 text-sm hover:bg-canvas"
                title={`${label}: ${formatMoney(value)} pro Monat (${Math.round((value / total) * 100)} %)`}
              >
                <span className="truncate">{label}</span>
                <span className="h-2.5 rounded-r-[4px] bg-accent/85" style={{ width: `${(value / max) * 100}%` }} />
                <span className="tabular w-24 text-right font-medium">{formatMoney(value)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function Activity() {
  const client = useQueryClient();
  const activity = useActivity();
  const seen = useMutation({
    mutationFn: () => post("/activity/seen"),
    onSuccess: () => client.invalidateQueries({ queryKey: ["activity"] }),
  });
  const items = activity.data?.items ?? [];
  return (
    <Card
      title="Neu seit deinem letzten Blick"
      description="Änderungen anderer Haushaltsmitglieder"
      action={
        items.length > 0 ? (
          <button onClick={() => seen.mutate()} className="text-sm font-medium text-accent-ink hover:underline">
            Gesehen
          </button>
        ) : (
          <History className="h-5 w-5 text-muted" strokeWidth={1.75} />
        )
      }
    >
      {items.length === 0 ? (
        <p className="text-sm text-muted">Keine Änderungen von anderen.</p>
      ) : (
        <ul className="-mx-2">
          {items.slice(0, 8).map((a, i) => (
            <li key={i}>
              <Link
                to={`/vertraege/${a.contract_id}`}
                className="block rounded-[var(--radius-control)] px-2 py-2 hover:bg-canvas"
              >
                <span className="block text-sm">
                  <span className="font-medium">{a.user_name}</span>{" "}
                  {a.field === null
                    ? a.new_value === "angelegt"
                      ? "hat angelegt:"
                      : "hat gelöscht:"
                    : `hat ${FIELD_LABELS[a.field] ?? a.field} geändert bei`}{" "}
                  <span className="font-medium">{a.contract_title}</span>
                </span>
                <span className="block text-xs text-muted">{formatDateTime(a.at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** Optimization hints with the estimated saving per year, largest first. */
function Savings() {
  const { data } = useOptimizations();
  const [all, setAll] = useState(false);
  if (!data || data.items.length === 0) return null;
  const shown = all ? data.items : data.items.slice(0, 6);
  return (
    <div className="mt-6">
      <Card
        title="Sparpotenzial"
        description={`Etwa ${formatMoney(data.total_saving)} im Jahr, wenn ihr alle Hinweise umsetzt. Hinweise ein- und ausschalten: Stammdaten → Prüfregeln.`}
        action={<PiggyBank className="h-5 w-5 text-muted" strokeWidth={1.75} />}
      >
        <ul className="-mx-2">
          {shown.map((item) => (
            <li key={`${item.contract_id}-${item.kind}`}>
              <Link to={`/vertraege/${item.contract_id}`} className="flex items-start gap-3 rounded-[var(--radius-control)] px-2 py-2.5 hover:bg-canvas">
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">
                    {item.title}
                    {item.related_titles.length > 0 && <span className="font-normal text-muted"> und {item.related_titles.join(", ")}</span>}
                  </span>
                  <span className="block text-sm text-muted">
                    {item.label}: {item.detail}
                  </span>
                </span>
                <span className="tabular shrink-0 text-right text-sm">
                  {item.saving ? (
                    <>
                      <span className="block font-medium">{formatMoney(item.saving)}</span>
                      <span className="block text-xs text-muted">im Jahr</span>
                    </>
                  ) : (
                    <span className="text-xs text-muted">Ersparnis offen</span>
                  )}
                </span>
              </Link>
            </li>
          ))}
        </ul>
        {data.items.length > 6 && (
          <button onClick={() => setAll(!all)} className="mt-2 text-sm text-accent-ink hover:underline">
            {all ? "Weniger anzeigen" : `Alle ${data.items.length} Hinweise anzeigen`}
          </button>
        )}
      </Card>
    </div>
  );
}
