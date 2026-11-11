import { Wallet } from "lucide-react";
import { Link } from "react-router-dom";

import { Card, PageTitle } from "../components/Layout";
import { EmptyState } from "../components/ui";
import { useAreaLabel, useContracts } from "../queries";
import { type Contract, formatMoney } from "../types";
import { LiquidityCard } from "./LiquidityCard";

interface Row {
  key: string;
  label: string;
  value: number;
  count: number;
  to?: string;
}

/** Sum monthly cost per group; `key` returns [filter value for the drill-down, label]. */
function groupBy(
  contracts: Contract[],
  key: (c: Contract) => [string, string],
  param: string,
): Row[] {
  const map = new Map<string, Row>();
  for (const c of contracts) {
    const [value, label] = key(c);
    const row = map.get(value) ?? {
      key: value,
      label,
      value: 0,
      count: 0,
      to: `/vertraege?${param}=${encodeURIComponent(value)}`,
    };
    row.value += Number(c.monthly_cost ?? 0);
    row.count += 1;
    map.set(value, row);
  }
  return [...map.values()].sort((a, b) => b.value - a.value);
}

/**
 * Ranked horizontal bars: one series, one hue (the accent), value labels in ink,
 * bars anchored at zero with rounded data ends, hover highlight plus native tooltip.
 */
function Bars({ rows, total }: { rows: Row[]; total: number }) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="space-y-1">
      {rows.map((r) => {
        const share = total ? (r.value / total) * 100 : 0;
        const content = (
          <span
            className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-3 rounded-[var(--radius-control)] px-2 py-1.5 hover:bg-canvas"
            title={`${r.label}: ${formatMoney(r.value)} pro Monat, ${share.toLocaleString("de-DE", { maximumFractionDigits: 0 })} %, ${r.count} Verträge`}
          >
            <span className="truncate text-sm">{r.label}</span>
            <span className="h-3 rounded-r-[4px] bg-accent/85" style={{ width: `${Math.max((r.value / max) * 100, 0.5)}%` }} />
            <span className="tabular w-24 text-right text-sm font-medium">{formatMoney(r.value)}</span>
          </span>
        );
        return <li key={r.key}>{r.to ? <Link to={r.to}>{content}</Link> : content}</li>;
      })}
    </ul>
  );
}

export function CostsPage() {
  const { data: contracts = [], isPending } = useContracts();
  const areaLabel = useAreaLabel();
  const running = contracts.filter((c) => c.status === "active" || c.status === "cancelled");
  const monthly = running.reduce((s, c) => s + Number(c.monthly_cost ?? 0), 0);
  const withoutPrice = running.filter((c) => !c.monthly_cost).length;

  if (!isPending && running.length === 0) {
    return (
      <>
        <PageTitle>Kosten</PageTitle>
        <EmptyState icon={Wallet} title="Noch keine Kosten">
          Sobald Verträge mit Preis erfasst sind, siehst du hier, wofür das Geld des Haushalts geht.
        </EmptyState>
      </>
    );
  }

  const byArea = groupBy(
    running,
    (c) => (c.area ? [c.area, areaLabel(c.area)] : ["none", "Ohne Bereich"]),
    "area",
  );
  const byPerson = groupBy(
    running,
    (c) => (c.holder_person_id ? [c.holder_person_id, c.holder_name ?? ""] : ["none", "Ohne Vertragsnehmer"]),
    "person",
  );
  const byPayment = groupBy(
    running,
    (c) => (c.payment_method ? [c.payment_method, c.payment_method] : ["none", "Ohne Angabe"]),
    "payment",
  );
  const top: Row[] = [...running]
    .filter((c) => c.monthly_cost)
    .sort((a, b) => Number(b.monthly_cost) - Number(a.monthly_cost))
    .slice(0, 10)
    .map((c) => ({ key: c.id, label: c.title, value: Number(c.monthly_cost), count: 1, to: `/vertraege/${c.id}` }));

  return (
    <>
      <PageTitle description="Laufende Verträge: wann welche Zahlung fällig wird und was sie umgerechnet pro Monat kosten. Arbeitspreise je kWh sind noch nicht enthalten.">
        Kosten
      </PageTitle>

      <section className="mb-6 grid grid-cols-2 divide-x divide-line rounded-[var(--radius-panel)] border border-line bg-surface md:grid-cols-3">
        <div className="p-5">
          <p className="tabular text-[26px] font-semibold tracking-tight">{formatMoney(monthly)}</p>
          <p className="text-sm text-muted">pro Monat</p>
        </div>
        <div className="p-5">
          <p className="tabular text-[26px] font-semibold tracking-tight">{formatMoney(monthly * 12)}</p>
          <p className="text-sm text-muted">pro Jahr</p>
        </div>
        <div className="col-span-2 border-t border-line p-5 md:col-span-1 md:border-t-0">
          <p className="tabular text-[26px] font-semibold tracking-tight">{withoutPrice}</p>
          <p className="text-sm text-muted">
            {withoutPrice === 0 ? "Alle Verträge haben einen Preis" : "Verträge ohne Preis, nicht mitgezählt"}
          </p>
        </div>
      </section>

      <div className="mb-6">
        <LiquidityCard />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Nach Bereich" description="pro Monat · anklicken zeigt die Verträge">
          <Bars rows={byArea} total={monthly} />
        </Card>
        <Card title="Nach Vertragsnehmer" description="pro Monat · anklicken zeigt die Verträge">
          <Bars rows={byPerson} total={monthly} />
        </Card>
        <Card title="Die zehn größten Posten" description="pro Monat · anklicken öffnet den Vertrag">
          <Bars rows={top} total={monthly} />
        </Card>
        <Card title="Nach Zahlungsweg" description="pro Monat · anklicken zeigt die Verträge">
          <Bars rows={byPayment} total={monthly} />
        </Card>
      </div>
    </>
  );
}
