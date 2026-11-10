import { Link, useNavigate } from "react-router-dom";

import { Card, PageTitle } from "../components/Layout";
import { TrafficLight } from "../components/TrafficLight";
import { ErrorText } from "../components/ui";
import { useContracts } from "../queries";
import { AREA_LABELS, formatDate, formatMoney, STATUS_LABELS } from "../types";

/** Simple list for phase 2; filters and grouping follow in phase 3. */
export function ContractsPage({ canCreate }: { canCreate: boolean }) {
  const { data: contracts, error, isPending } = useContracts();
  const navigate = useNavigate();

  return (
    <>
      <PageTitle
        action={
          canCreate && (
            <Link
              to="/vertraege/neu"
              className="rounded-lg bg-ink px-4 py-2 text-sm font-medium text-white hover:bg-ink-soft"
            >
              Neuer Vertrag
            </Link>
          )
        }
      >
        Verträge
      </PageTitle>
      <ErrorText error={error} />
      {isPending ? null : !contracts?.length ? (
        <Card>
          <p className="text-sm text-ink-soft">
            Noch keine Verträge erfasst. Tipp: Mit dem Wallos-Abgleich siehst du, welche Abos
            schon bekannt sind.
          </p>
        </Card>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-line bg-white">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-line text-xs text-ink-soft">
              <tr>
                <th className="px-4 py-3 font-medium">
                  <span className="sr-only">Ampel</span>
                </th>
                <th className="px-4 py-3 font-medium">Vertrag</th>
                <th className="hidden px-4 py-3 font-medium md:table-cell">Art</th>
                <th className="hidden px-4 py-3 font-medium md:table-cell">Vertragsnehmer</th>
                <th className="px-4 py-3 text-right font-medium">pro Monat</th>
                <th className="px-4 py-3 font-medium">Letzter Kündigungstag</th>
              </tr>
            </thead>
            <tbody>
              {contracts.map((c) => (
                <tr
                  key={c.id}
                  className="cursor-pointer border-b border-line last:border-0 hover:bg-paper"
                  onClick={() => navigate(`/vertraege/${c.id}`)}
                >
                  <td className="px-4 py-3">
                    <TrafficLight light={c.deadline.traffic_light} />
                  </td>
                  <td className="px-4 py-3">
                    <Link to={`/vertraege/${c.id}`} className="font-medium">
                      {c.title}
                    </Link>
                    <div className="text-xs text-ink-soft">
                      {[c.provider_name, c.status !== "active" && STATUS_LABELS[c.status]]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                  </td>
                  <td className="hidden px-4 py-3 md:table-cell">
                    {c.contract_type_name ?? "–"}
                    {c.area && <div className="text-xs text-ink-soft">{AREA_LABELS[c.area]}</div>}
                  </td>
                  <td className="hidden px-4 py-3 md:table-cell">{c.holder_name ?? "–"}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {formatMoney(c.monthly_cost)}
                  </td>
                  <td className="px-4 py-3">
                    {c.deadline.cancelled
                      ? `gekündigt zum ${formatDate(c.deadline.term_end)}`
                      : formatDate(c.deadline.last_cancellation_day)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
