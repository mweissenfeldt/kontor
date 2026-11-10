import { FileStack, Plus, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { PageTitle } from "../components/Layout";
import { daysPhrase, TrafficLight } from "../components/TrafficLight";
import { EmptyState, ErrorText } from "../components/ui";
import { useContracts } from "../queries";
import { AREA_LABELS, type Contract, formatDate, formatMoney, STATUS_LABELS } from "../types";

type Filter = "all" | "act" | "care" | "ended";

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "Alle" },
  { id: "act", label: "Fristen bald" },
  { id: "care", label: "Angaben fehlen" },
  { id: "ended", label: "Gekündigt & beendet" },
];

function matches(c: Contract, filter: Filter): boolean {
  switch (filter) {
    case "act":
      return c.deadline.traffic_light === "red" || c.deadline.traffic_light === "yellow";
    case "care":
      return c.status !== "ended" && (c.deadline.traffic_light === "grey" || !c.monthly_cost);
    case "ended":
      return c.status === "cancelled" || c.status === "ended";
    default:
      return c.status !== "ended";
  }
}

/** Soft colour per provider name, so rows are easier to scan. */
function avatarTone(name: string): string {
  const tones = [
    "bg-[#e1f0f0] text-[#0a5560]",
    "bg-[#e8ecf7] text-[#34467a]",
    "bg-[#f1e8f3] text-[#6b3a76]",
    "bg-[#eaf2e2] text-[#3f6223]",
    "bg-[#f6ece2] text-[#7a4a1d]",
  ];
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return tones[hash % tones.length];
}

export function ContractsPage({ canCreate }: { canCreate: boolean }) {
  const { data: contracts, error, isPending } = useContracts();
  const [params] = useSearchParams();
  const [filter, setFilter] = useState<Filter>(params.get("pflege") ? "care" : "all");
  const [query, setQuery] = useState("");

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (contracts ?? [])
      .filter((c) => matches(c, filter))
      .filter(
        (c) =>
          !q ||
          [c.title, c.provider_name, c.contract_type_name, c.holder_name, c.contract_number]
            .filter(Boolean)
            .some((v) => v!.toLowerCase().includes(q)),
      );
  }, [contracts, filter, query]);

  const counts = Object.fromEntries(
    FILTERS.map((f) => [f.id, (contracts ?? []).filter((c) => matches(c, f.id)).length]),
  ) as Record<Filter, number>;

  return (
    <>
      <PageTitle
        description="Alle Verträge des Haushalts mit Kosten und Kündigungstag."
        action={
          canCreate && (
            <Link
              to="/vertraege/neu"
              className="inline-flex items-center gap-2 rounded-[var(--radius-control)] bg-accent px-4 py-2.5 text-[15px] font-medium text-white hover:bg-accent-ink"
            >
              <Plus className="h-4 w-4" strokeWidth={2} />
              Neuer Vertrag
            </Link>
          )
        }
      >
        Verträge
      </PageTitle>
      <ErrorText error={error} />

      {!isPending && !contracts?.length ? (
        <EmptyState icon={FileStack} title="Noch keine Verträge">
          Lege den ersten Vertrag an oder übernimm deine Abos aus dem{" "}
          <Link to="/wallos" className="text-accent-ink underline underline-offset-4">
            Wallos-Import
          </Link>
          .
        </EmptyState>
      ) : (
        <>
          <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex gap-1.5 overflow-x-auto pb-1 md:pb-0">
              {FILTERS.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setFilter(f.id)}
                  className={`shrink-0 rounded-full px-3.5 py-1.5 text-sm transition-colors ${
                    filter === f.id
                      ? "bg-ink text-white"
                      : "border border-line bg-surface text-muted hover:text-ink"
                  }`}
                >
                  {f.label}
                  <span className="tabular ml-1.5 opacity-60">{counts[f.id]}</span>
                </button>
              ))}
            </div>
            <label className="relative md:w-72">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted"
                strokeWidth={1.75}
              />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Suchen"
                aria-label="Verträge durchsuchen"
                className="w-full rounded-full border border-line bg-surface py-2 pr-4 pl-9 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
              />
            </label>
          </div>

          <div className="overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface">
            <div className="hidden grid-cols-[minmax(0,1fr)_160px_120px_190px] gap-4 border-b border-line px-5 py-3 text-xs font-medium text-muted md:grid">
              <span>Vertrag</span>
              <span>Vertragsnehmer</span>
              <span className="text-right">pro Monat</span>
              <span>Kündigen bis</span>
            </div>
            {visible.length === 0 ? (
              <p className="px-5 py-10 text-center text-sm text-muted">
                Keine Verträge für diese Auswahl.
              </p>
            ) : (
              <ul className="divide-y divide-line">
                {visible.map((c) => (
                  <li key={c.id}>
                    <Link
                      to={`/vertraege/${c.id}`}
                      className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 px-5 py-3.5 hover:bg-canvas md:grid-cols-[minmax(0,1fr)_160px_120px_190px]"
                    >
                      <span className="flex min-w-0 items-center gap-3">
                        <span
                          className={`grid h-9 w-9 shrink-0 place-items-center rounded-[10px] text-sm font-semibold ${avatarTone(
                            c.provider_name ?? c.title,
                          )}`}
                          aria-hidden
                        >
                          {(c.provider_name ?? c.title).charAt(0).toUpperCase()}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate font-medium">{c.title}</span>
                          <span className="block truncate text-sm text-muted">
                            {[
                              c.contract_type_name,
                              c.area && !c.contract_type_name ? AREA_LABELS[c.area] : null,
                              c.status !== "active" ? STATUS_LABELS[c.status] : null,
                            ]
                              .filter(Boolean)
                              .join(", ") || "ohne Vertragsart"}
                          </span>
                        </span>
                      </span>
                      <span className="hidden truncate text-sm md:block">{c.holder_name ?? "–"}</span>
                      <span className="tabular text-right text-[15px] font-medium">
                        {formatMoney(c.monthly_cost)}
                      </span>
                      <span className="col-span-2 flex items-center gap-2 pl-12 text-sm md:col-span-1 md:pl-0">
                        <TrafficLight light={c.deadline.traffic_light} />
                        {c.deadline.cancelled ? (
                          <span className="text-muted">gekündigt zum {formatDate(c.deadline.term_end)}</span>
                        ) : c.deadline.last_cancellation_day ? (
                          <span>
                            {formatDate(c.deadline.last_cancellation_day)}
                            <span className="ml-1.5 text-muted">{daysPhrase(c.deadline.days_left)}</span>
                          </span>
                        ) : (
                          <span className="text-muted">Angaben fehlen</span>
                        )}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </>
  );
}
