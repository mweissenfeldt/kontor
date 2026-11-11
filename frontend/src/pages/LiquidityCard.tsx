import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { Card } from "../components/Layout";
import { ErrorText } from "../components/ui";
import { usePayments } from "../queries";
import { formatMoney } from "../types";

const MONTH = new Intl.DateTimeFormat("de-DE", { month: "short" });
const MONTH_LONG = new Intl.DateTimeFormat("de-DE", { month: "long", year: "numeric" });
const EVERY: Record<number, string> = { 1: "monatlich", 3: "vierteljährlich", 6: "halbjährlich", 12: "jährlich" };

const monthDate = (key: string) => new Date(`${key}-01T00:00:00`);
const dayMonth = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}.`;

/**
 * Liquidity preview: what is actually debited per month over the next 12 months.
 * One series in the accent, a dashed line for the monthly average, value labels only
 * on months clearly above average ("die dicken Brocken"). Clicking a month lists its payments.
 */
export function LiquidityCard() {
  const forecast = usePayments();
  const data = forecast.data;
  const [selected, setSelected] = useState<string | null>(null);
  if (!data) {
    return (
      <Card title="Zahlungen der nächsten 12 Monate">
        <ErrorText error={forecast.error} />
      </Card>
    );
  }

  const months = data.months.map((m) => {
    const rare = m.payments.filter((p) => p.every_months > 1);
    const regular = m.payments.filter((p) => p.every_months <= 1);
    return {
      ...m,
      rare,
      regular,
      rareSum: rare.reduce((s, p) => s + Number(p.amount), 0),
      regularSum: regular.reduce((s, p) => s + Number(p.amount), 0),
    };
  });
  const max = Math.max(...months.map((m) => Number(m.total)), 1);
  const average = Number(data.total) / months.length;
  // Label only the three months with the largest rare payments ("die dicken Brocken").
  const labelled = new Set(
    [...months].filter((m) => m.rareSum > 0).sort((a, b) => b.rareSum - a.rareSum).slice(0, 3).map((m) => m.month),
  );
  const peak = months.reduce((a, b) => (b.rareSum > a.rareSum ? b : a), months[0]);
  const active = months.find((m) => m.month === (selected ?? peak.month)) ?? peak;
  const chartHeight = 160;

  return (
    <Card
      title="Zahlungen der nächsten 12 Monate"
      description={`Was tatsächlich abgebucht wird; Durchschnitt ${formatMoney(average)} pro Monat (gestrichelt). Monat anklicken zeigt die Zahlungen.`}
    >
      <div className="mb-7 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-[3px] bg-accent" /> vierteljährlich bis jährlich
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-[3px] bg-accent/30" /> monatlich
        </span>
      </div>
      <div className="relative" style={{ height: chartHeight + 28 }}>
        <div
          className="pointer-events-none absolute inset-x-0 border-t border-dashed border-muted/60"
          style={{ top: chartHeight - (average / max) * chartHeight }}
          aria-hidden
        />
        <div className="absolute inset-x-0 top-0 grid grid-cols-12 items-end gap-1 sm:gap-2" style={{ height: chartHeight }}>
          {months.map((m) => {
            const value = Number(m.total);
            const isActive = m.month === active.month;
            const name = MONTH_LONG.format(monthDate(m.month));
            return (
              <button
                key={m.month}
                type="button"
                onClick={() => setSelected(m.month)}
                aria-pressed={isActive}
                aria-label={`${name}: ${formatMoney(value)}, davon ${formatMoney(m.rareSum)} seltene Zahlungen`}
                title={`${name}: ${formatMoney(value)} (monatlich ${formatMoney(m.regularSum)}, selten ${formatMoney(m.rareSum)})`}
                className={`group relative flex h-full flex-col justify-end rounded-t-[6px] ${isActive ? "bg-canvas" : "hover:bg-canvas"}`}
              >
                {labelled.has(m.month) && (
                  <span
                    className="tabular absolute inset-x-[-8px] pb-1 text-center text-[10px] font-medium whitespace-nowrap text-ink sm:text-xs"
                    style={{ bottom: `${(value / max) * 100}%` }}
                  >
                    +{Math.round(m.rareSum).toLocaleString("de-DE")}
                  </span>
                )}
                <span className="mx-auto flex w-full max-w-10 flex-col justify-end" style={{ height: `${(value / max) * 100}%` }}>
                  {m.rareSum > 0 && (
                    <span
                      className={`rounded-t-[4px] ${isActive ? "bg-accent-ink" : "bg-accent group-hover:bg-accent-ink"}`}
                      style={{ height: `${(m.rareSum / value) * 100}%`, minHeight: 3 }}
                    />
                  )}
                  {m.regularSum > 0 && (
                    <span
                      className={`${m.rareSum > 0 ? "mt-[2px]" : "rounded-t-[4px]"} bg-accent/30`}
                      style={{ height: `${(m.regularSum / value) * 100}%` }}
                    />
                  )}
                </span>
              </button>
            );
          })}
        </div>
        <div className="absolute inset-x-0 bottom-0 grid grid-cols-12 gap-1 border-t border-line pt-1.5 sm:gap-2">
          {months.map((m, i) => {
            const d = monthDate(m.month);
            return (
              <span key={m.month} className={`text-center text-[11px] sm:text-xs ${m.month === active.month ? "font-semibold text-ink" : "text-muted"}`}>
                {MONTH.format(d).replace(".", "")}
                {(i === 0 || d.getMonth() === 0) && <span className="hidden sm:inline"> {String(d.getFullYear()).slice(2)}</span>}
              </span>
            );
          })}
        </div>
      </div>

      <section className="mt-6">
        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-2">
          <h3 className="font-semibold">{MONTH_LONG.format(monthDate(active.month))}</h3>
          <span className="tabular font-semibold">{formatMoney(active.total)}</span>
        </div>
        {active.rare.length === 0 ? (
          <p className="py-3 text-sm text-muted">Keine vierteljährlichen, halbjährlichen oder jährlichen Zahlungen.</p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {active.rare.map((p) => (
              <li key={`${p.contract_id}-${p.due}`}>
                <Link to={`/vertraege/${p.contract_id}`} className="flex items-center gap-3 py-2 hover:text-accent-ink">
                  <span className="tabular w-12 shrink-0 text-muted">{dayMonth(p.due)}</span>
                  <span className="min-w-0 flex-1 truncate font-medium">{p.title}</span>
                  <span className="hidden text-xs text-muted sm:inline">{EVERY[p.every_months] ?? `alle ${p.every_months} Monate`}</span>
                  <span className="tabular w-24 text-right font-medium">{formatMoney(p.amount)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {active.regular.length > 0 && (
          <details className="group/regular border-t border-line text-sm">
            <summary className="flex cursor-pointer list-none items-center gap-3 py-2 text-muted hover:text-ink">
              <ChevronDown className="h-4 w-4 transition-transform group-open/regular:rotate-180" />
              <span className="flex-1">
                Monatliche Zahlungen ({active.regular.length} {active.regular.length === 1 ? "Vertrag" : "Verträge"})
              </span>
              <span className="tabular w-24 text-right">{formatMoney(active.regularSum)}</span>
            </summary>
            <ul className="divide-y divide-line pb-1 pl-7">
              {active.regular.map((p) => (
                <li key={`${p.contract_id}-${p.due}`}>
                  <Link to={`/vertraege/${p.contract_id}`} className="flex items-center gap-3 py-1.5 hover:text-accent-ink">
                    <span className="tabular w-12 shrink-0 text-muted">{p.estimated ? "–" : dayMonth(p.due)}</span>
                    <span className="min-w-0 flex-1 truncate">{p.title}</span>
                    <span className="tabular w-24 text-right">{formatMoney(p.amount)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </details>
        )}
      </section>

      {(data.unscheduled.length > 0 || data.without_price > 0) && (
        <section className="mt-5 rounded-[var(--radius-control)] bg-canvas p-4 text-sm">
          {data.unscheduled.length > 0 && (
            <>
              <p className="font-medium">Ohne „Fällig am“, nicht in der Vorschau</p>
              <p className="mt-0.5 text-muted">Am Vertrag unter „Zahlung“ einen Zahlungstermin eintragen, dann erscheint die Zahlung im richtigen Monat.</p>
              <ul className="mt-2 space-y-1">
                {data.unscheduled.map((u) => (
                  <li key={u.contract_id}>
                    <Link to={`/vertraege/${u.contract_id}`} className="flex items-center gap-3 hover:text-accent-ink">
                      <span className="min-w-0 flex-1 truncate">{u.title}</span>
                      <span className="hidden text-xs text-muted sm:inline">{EVERY[u.every_months] ?? `alle ${u.every_months} Monate`}</span>
                      <span className="tabular w-24 text-right">{formatMoney(u.amount)}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
          {data.without_price > 0 && (
            <p className={`text-muted ${data.unscheduled.length > 0 ? "mt-3" : ""}`}>
              {data.without_price === 1 ? "1 Vertrag hat" : `${data.without_price} Verträge haben`} keinen Preis und fehlt in der Vorschau.
            </p>
          )}
        </section>
      )}
    </Card>
  );
}
