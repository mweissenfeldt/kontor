import { Link } from "react-router-dom";

import { Card, PageTitle } from "../components/Layout";
import { TrafficLight } from "../components/TrafficLight";
import { useContracts } from "../queries";
import { type Contract, formatDate, formatMoney } from "../types";

/** First version of the start page; layout and figures are refined in phase 3. */
export function OverviewPage() {
  const { data: contracts = [] } = useContracts();
  const running = contracts.filter((c) => c.status === "active" || c.status === "cancelled");
  const act = running.filter((c) => c.deadline.traffic_light === "red");
  const soon = running.filter((c) => c.deadline.traffic_light === "yellow");
  const care = running.filter((c) => c.deadline.traffic_light === "grey" || !c.monthly_cost);
  const monthly = running.reduce((sum, c) => sum + Number(c.monthly_cost ?? 0), 0);

  return (
    <>
      <PageTitle>Übersicht</PageTitle>
      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <Card>
          <p className="text-xs text-ink-soft">Laufende Verträge</p>
          <p className="text-2xl font-semibold tabular-nums">{running.length}</p>
        </Card>
        <Card>
          <p className="text-xs text-ink-soft">Kosten pro Monat</p>
          <p className="text-2xl font-semibold tabular-nums">{formatMoney(monthly)}</p>
        </Card>
        <Card>
          <p className="text-xs text-ink-soft">Kosten pro Jahr</p>
          <p className="text-2xl font-semibold tabular-nums">{formatMoney(monthly * 12)}</p>
        </Card>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        <Column title="Jetzt handeln" hint="Frist in weniger als 30 Tagen" items={act} />
        <Column title="Demnächst" hint="Frist in weniger als 90 Tagen" items={soon} />
        <Column title="Pflege" hint="Frist oder Preis fehlen" items={care} />
      </div>
    </>
  );
}

function Column({ title, hint, items }: { title: string; hint: string; items: Contract[] }) {
  return (
    <Card>
      <h2 className="font-semibold">{title}</h2>
      <p className="mb-4 text-sm text-ink-soft">{hint}</p>
      {items.length === 0 ? (
        <p className="text-sm text-ink-soft">Nichts offen.</p>
      ) : (
        <ul className="space-y-2">
          {items.map((c) => (
            <li key={c.id}>
              <Link to={`/vertraege/${c.id}`} className="flex items-start gap-2 text-sm">
                <span className="mt-1">
                  <TrafficLight light={c.deadline.traffic_light} />
                </span>
                <span>
                  <span className="font-medium">{c.title}</span>
                  <span className="block text-xs text-ink-soft">
                    {c.deadline.last_cancellation_day
                      ? `kündigen bis ${formatDate(c.deadline.last_cancellation_day)}`
                      : c.deadline.traffic_light === "grey"
                        ? "Beginn oder Frist fehlt"
                        : "Preis fehlt"}
                  </span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
