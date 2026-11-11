import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bookmark, Columns3, FileStack, FileUp, Plus, Search, SlidersHorizontal, Trash2, X } from "lucide-react";
import { type ReactNode, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { del, post } from "../api";
import { PageTitle } from "../components/Layout";
import { daysPhrase, TrafficLight } from "../components/TrafficLight";
import { EmptyState, ErrorText } from "../components/ui";
import { useAreaLabel, useAreas, useContracts, useContractTypes, usePersons, useViews } from "../queries";
import {
  type Area,
  type Contract,
  DECISION_LABELS,
  formatDate,
  careReason,
  formatMoney,
  type SavedView,
  STATUS_LABELS,
} from "../types";

type Status = "all" | "act" | "care" | "ended";
type Group = "none" | "holder" | "type" | "area" | "provider";
type Column =
  | "holder"
  | "provider"
  | "monthly"
  | "yearly"
  | "deadline"
  | "decision"
  | "number"
  | "payment";

// "none" selects contracts without a value (e.g. no area), used by drill-downs.
interface ViewConfig {
  status: Status;
  person: string | null;
  type: string | null;
  area: Area | "none" | null;
  payment: string | null;
  group: Group;
  columns: Column[];
}

const DEFAULT_CONFIG: ViewConfig = {
  status: "all",
  person: null,
  type: null,
  area: null,
  payment: null,
  group: "none",
  columns: ["holder", "monthly", "deadline"],
};

const STATUSES: { id: Status; label: string }[] = [
  { id: "all", label: "Laufend" },
  { id: "act", label: "Fristen bald" },
  { id: "care", label: "Angaben fehlen" },
  { id: "ended", label: "Gekündigt & beendet" },
];

const GROUPS: { id: Group; label: string }[] = [
  { id: "none", label: "Keine Gruppierung" },
  { id: "holder", label: "nach Vertragsnehmer" },
  { id: "type", label: "nach Vertragsart" },
  { id: "area", label: "nach Bereich" },
  { id: "provider", label: "nach Anbieter" },
];

const COLUMNS: Record<Column, { label: string; align?: "right"; render: (c: Contract) => ReactNode }> = {
  holder: { label: "Vertragsnehmer", render: (c) => c.holder_name ?? "–" },
  provider: { label: "Anbieter", render: (c) => c.provider_name ?? "–" },
  monthly: {
    label: "pro Monat",
    align: "right",
    render: (c) => <span className="tabular font-medium">{formatMoney(c.monthly_cost)}</span>,
  },
  yearly: {
    label: "pro Jahr",
    align: "right",
    render: (c) => (
      <span className="tabular">{c.monthly_cost ? formatMoney(Number(c.monthly_cost) * 12) : "–"}</span>
    ),
  },
  deadline: { label: "Kündigen bis", render: (c) => <DeadlineCell c={c} /> },
  decision: {
    label: "Entscheidung",
    render: (c) => (c.decision ? DECISION_LABELS[c.decision.decision] : <span className="text-muted">offen</span>),
  },
  number: { label: "Vertragsnummer", render: (c) => c.contract_number ?? "–" },
  payment: { label: "Zahlungsweg", render: (c) => c.payment_method ?? "–" },
};

function matchesStatus(c: Contract, status: Status): boolean {
  switch (status) {
    case "act":
      return c.deadline.traffic_light === "red" || c.deadline.traffic_light === "yellow";
    case "care":
      return careReason(c) !== null;
    case "ended":
      return c.status === "cancelled" || c.status === "ended";
    default:
      return c.status !== "ended";
  }
}

function groupKey(c: Contract, group: Group, areaLabel: (key: string | null) => string): string {
  switch (group) {
    case "holder":
      return c.holder_name ?? "Ohne Vertragsnehmer";
    case "type":
      return c.contract_type_name ?? "Ohne Vertragsart";
    case "area":
      return areaLabel(c.area);
    case "provider":
      return c.provider_name ?? "Ohne Anbieter";
    default:
      return "";
  }
}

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

function DeadlineCell({ c }: { c: Contract }) {
  return (
    <span className="flex items-center gap-2">
      <TrafficLight light={c.deadline.traffic_light} label={c.deadline.not_cancellable ? "nicht kündbar" : undefined} />
      {c.deadline.cancelled ? (
        <span className="text-muted">gekündigt zum {formatDate(c.deadline.term_end)}</span>
      ) : c.deadline.last_cancellation_day ? (
        <span>
          {formatDate(c.deadline.last_cancellation_day)}
          <span className="ml-1.5 text-muted">{daysPhrase(c.deadline.days_left)}</span>
        </span>
      ) : c.deadline.not_cancellable ? (
        <span className="text-muted">nicht kündbar</span>
      ) : (
        <span className="text-muted">Angaben fehlen</span>
      )}
    </span>
  );
}

function sum(contracts: Contract[]): number {
  return contracts.reduce((s, c) => s + Number(c.monthly_cost ?? 0), 0);
}

const selectClass =
  "rounded-full border border-line bg-surface py-1.5 pr-8 pl-3.5 text-sm outline-none focus:border-accent appearance-none bg-no-repeat bg-[length:14px] bg-[right_0.6rem_center]";
const chevron = {
  backgroundImage:
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%235d6b72' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")",
};

export function ContractsPage({ canCreate }: { canCreate: boolean }) {
  const client = useQueryClient();
  const { data: contracts, error, isPending } = useContracts();
  const types = useContractTypes();
  const areas = useAreas();
  const areaLabel = useAreaLabel();
  const persons = usePersons();
  const views = useViews();
  const [params] = useSearchParams();
  // Drill-downs (Kosten, Übersicht) open this page with filters in the address.
  const [config, setConfig] = useState<ViewConfig>({
    ...DEFAULT_CONFIG,
    status: params.get("pflege") ? "care" : "all",
    person: params.get("person"),
    type: params.get("type"),
    area: params.get("area") as ViewConfig["area"],
    payment: params.get("payment"),
  });
  const [query, setQuery] = useState("");
  const [showColumns, setShowColumns] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [activeView, setActiveView] = useState<string | null>(null);
  const set = (patch: Partial<ViewConfig>) => {
    setConfig((c) => ({ ...c, ...patch }));
    setActiveView(null);
  };

  const saveView = useMutation({
    mutationFn: (name: string) => post<SavedView>("/views", { name, config }),
    onSuccess: (view) => {
      client.invalidateQueries({ queryKey: ["views"] });
      setActiveView(view.id);
    },
  });
  const deleteView = useMutation({
    mutationFn: (id: string) => del(`/views/${id}`),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["views"] });
      setActiveView(null);
    },
  });

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (contracts ?? []).filter(
      (c) =>
        matchesStatus(c, config.status) &&
        (!config.person ||
          (config.person === "none"
            ? !c.holder_person_id
            : c.holder_person_id === config.person ||
              c.parties.some((p) => p.person_id === config.person))) &&
        (!config.type || c.contract_type_id === config.type) &&
        (!config.area || (config.area === "none" ? !c.area : c.area === config.area)) &&
        (!config.payment ||
          (config.payment === "none" ? !c.payment_method : c.payment_method === config.payment)) &&
        (!q ||
          [c.title, c.provider_name, c.contract_type_name, c.holder_name, c.contract_number]
            .filter(Boolean)
            .some((v) => v!.toLowerCase().includes(q))),
    );
  }, [contracts, config, query]);

  const groups = useMemo(() => {
    if (config.group === "none") return [{ key: "", items: filtered }];
    const map = new Map<string, Contract[]>();
    for (const c of filtered) {
      const key = groupKey(c, config.group, areaLabel);
      map.set(key, [...(map.get(key) ?? []), c]);
    }
    return [...map.entries()]
      .map(([key, items]) => ({ key, items }))
      .sort((a, b) => sum(b.items) - sum(a.items));
  }, [filtered, config.group, areas.data]);

  const counts = Object.fromEntries(
    STATUSES.map((s) => [s.id, (contracts ?? []).filter((c) => matchesStatus(c, s.id)).length]),
  ) as Record<Status, number>;
  const columns = config.columns;
  const hasFilter = config.person || config.type || config.area || config.payment;

  return (
    <>
      <PageTitle
        description="Alle Verträge des Haushalts mit Kosten und Kündigungstag."
        action={
          canCreate && (
            <div className="flex flex-wrap gap-2">
              <Link
                to="/vertraege/aus-dokument"
                className="inline-flex items-center gap-2 rounded-[var(--radius-control)] border border-line bg-surface px-4 py-2.5 text-[15px] font-medium hover:border-accent/50"
              >
                <FileUp className="h-4 w-4 text-accent" strokeWidth={2} />
                Aus Dokument anlegen
              </Link>
              <Link
                to="/vertraege/neu"
                className="inline-flex items-center gap-2 rounded-[var(--radius-control)] bg-accent px-4 py-2.5 text-[15px] font-medium text-white hover:bg-accent-ink"
              >
                <Plus className="h-4 w-4" strokeWidth={2} />
                Neuer Vertrag
              </Link>
            </div>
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
          {/* Row 1: status and search */}
          <div className="mb-3 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div className="flex gap-1.5 overflow-x-auto pb-1 md:pb-0">
              {STATUSES.map((s) => (
                <button
                  key={s.id}
                  onClick={() => set({ status: s.id })}
                  className={`shrink-0 rounded-full px-3.5 py-1.5 text-sm transition-colors ${
                    config.status === s.id
                      ? "bg-ink text-white"
                      : "border border-line bg-surface text-muted hover:text-ink"
                  }`}
                >
                  {s.label}
                  <span className="tabular ml-1.5 opacity-60">{counts[s.id]}</span>
                </button>
              ))}
            </div>
            <label className="relative md:w-64">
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

          {/* Row 2: filters, grouping, columns, views (behind a toggle on phones) */}
          <button
            onClick={() => setFiltersOpen((v) => !v)}
            aria-expanded={filtersOpen}
            className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3.5 py-1.5 text-sm md:hidden"
          >
            <SlidersHorizontal className="h-4 w-4 text-muted" strokeWidth={1.75} />
            Filter & Ansicht
            {hasFilter && <span className="h-1.5 w-1.5 rounded-full bg-accent" />}
          </button>
          <div className={`mb-4 flex-wrap items-center gap-2 md:flex ${filtersOpen ? "flex" : "hidden"}`}>
            <select
              aria-label="Person"
              className={selectClass}
              style={chevron}
              value={config.person ?? ""}
              onChange={(e) => set({ person: e.target.value || null })}
            >
              <option value="">Alle Personen</option>
              <option value="none">Ohne Vertragsnehmer</option>
              {(persons.data ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Vertragsart"
              className={selectClass}
              style={chevron}
              value={config.type ?? ""}
              onChange={(e) => set({ type: e.target.value || null })}
            >
              <option value="">Alle Vertragsarten</option>
              {(types.data ?? []).map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
            <select
              aria-label="Bereich"
              className={selectClass}
              style={chevron}
              value={config.area ?? ""}
              onChange={(e) => set({ area: (e.target.value || null) as Area | null })}
            >
              <option value="">Alle Bereiche</option>
              <option value="none">Ohne Bereich</option>
              {(areas.data ?? []).map((a) => (
                <option key={a.key} value={a.key}>
                  {a.name}
                </option>
              ))}
            </select>
            {config.payment && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/40 bg-accent-soft px-3 py-1.5 text-sm text-accent-ink">
                Zahlungsweg: {config.payment === "none" ? "ohne Angabe" : config.payment}
                <button onClick={() => set({ payment: null })} aria-label="Zahlungsweg-Filter entfernen">
                  <X className="h-3.5 w-3.5" />
                </button>
              </span>
            )}
            {hasFilter && (
              <button
                onClick={() => set({ person: null, type: null, area: null, payment: null })}
                className="inline-flex items-center gap-1 rounded-full px-2.5 py-1.5 text-sm text-muted hover:text-ink"
              >
                <X className="h-3.5 w-3.5" /> Filter zurücksetzen
              </button>
            )}
            <span className="hidden h-5 w-px bg-line md:block" />
            <select
              aria-label="Gruppierung"
              className={selectClass}
              style={chevron}
              value={config.group}
              onChange={(e) => set({ group: e.target.value as Group })}
            >
              {GROUPS.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.label}
                </option>
              ))}
            </select>
            <div className="relative hidden md:block">
              <button
                onClick={() => setShowColumns((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3.5 py-1.5 text-sm hover:border-muted/40"
                aria-expanded={showColumns}
              >
                <Columns3 className="h-4 w-4 text-muted" strokeWidth={1.75} />
                Spalten
              </button>
              {showColumns && (
                <div className="absolute top-full left-0 z-20 mt-2 w-56 rounded-[var(--radius-control)] border border-line bg-surface p-2 shadow-[0_12px_32px_-12px_rgba(22,35,43,0.25)]">
                  {(Object.keys(COLUMNS) as Column[]).map((col) => (
                    <label
                      key={col}
                      className="flex cursor-pointer items-center gap-2.5 rounded-md px-2 py-1.5 text-sm hover:bg-canvas"
                    >
                      <input
                        type="checkbox"
                        className="accent-[var(--color-accent)]"
                        checked={columns.includes(col)}
                        onChange={(e) =>
                          set({
                            columns: e.target.checked
                              ? (Object.keys(COLUMNS) as Column[]).filter(
                                  (k) => k === col || columns.includes(k),
                                )
                              : columns.filter((k) => k !== col),
                          })
                        }
                      />
                      {COLUMNS[col].label}
                    </label>
                  ))}
                </div>
              )}
            </div>

            <div className="ml-auto flex items-center gap-2">
              <Bookmark className="h-4 w-4 text-muted" strokeWidth={1.75} />
              <select
                aria-label="Gespeicherte Ansicht"
                className={selectClass}
                style={chevron}
                value={activeView ?? ""}
                onChange={(e) => {
                  const view = views.data?.find((v) => v.id === e.target.value);
                  if (view) {
                    setConfig({ ...DEFAULT_CONFIG, ...(view.config as Partial<ViewConfig>) });
                    setActiveView(view.id);
                  } else {
                    setConfig(DEFAULT_CONFIG);
                    setActiveView(null);
                  }
                }}
              >
                <option value="">Standardansicht</option>
                {(views.data ?? []).map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
              <button
                onClick={() => {
                  const current = views.data?.find((v) => v.id === activeView)?.name;
                  const name = prompt("Name der Ansicht", current ?? "");
                  if (name?.trim()) saveView.mutate(name.trim());
                }}
                className="rounded-full px-2.5 py-1.5 text-sm font-medium text-accent-ink hover:bg-accent-soft"
              >
                Speichern
              </button>
              {activeView && (
                <button
                  onClick={() => deleteView.mutate(activeView)}
                  aria-label="Ansicht löschen"
                  title="Ansicht löschen"
                  className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-urgent"
                >
                  <Trash2 className="h-4 w-4" strokeWidth={1.75} />
                </button>
              )}
            </div>
          </div>

          <div className="overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface">
            {filtered.length === 0 ? (
              <p className="px-5 py-12 text-center text-sm text-muted">Keine Verträge für diese Auswahl.</p>
            ) : (
              <table className="w-full table-fixed text-left text-[15px] md:table-auto">
                <thead className="hidden border-b border-line text-xs text-muted md:table-header-group">
                  <tr>
                    <th className="px-5 py-3 font-medium">Vertrag</th>
                    {columns.map((col) => (
                      <th
                        key={col}
                        className={`px-4 py-3 font-medium ${COLUMNS[col].align === "right" ? "text-right" : ""}`}
                      >
                        {COLUMNS[col].label}
                      </th>
                    ))}
                  </tr>
                </thead>
                {groups.map((g) => (
                  <tbody key={g.key} className="divide-y divide-line border-b border-line last:border-0">
                    {g.key && (
                      <tr className="bg-canvas/60">
                        <th colSpan={columns.length + 1} className="px-5 py-2.5 text-sm font-semibold">
                          <span className="flex items-baseline justify-between gap-3">
                            <span>
                              {g.key}
                              <span className="ml-2 font-normal text-muted">{g.items.length}</span>
                            </span>
                            <span className="tabular font-medium">{formatMoney(sum(g.items))} / Monat</span>
                          </span>
                        </th>
                      </tr>
                    )}
                    {g.items.map((c) => (
                      <tr key={c.id} className="group hover:bg-canvas">
                        <td className="px-5 py-3.5">
                          <Link to={`/vertraege/${c.id}`} className="flex min-w-0 items-center gap-3">
                            <span
                              className={`grid h-9 w-9 shrink-0 place-items-center rounded-[10px] text-sm font-semibold ${avatarTone(
                                c.provider_name ?? c.title,
                              )}`}
                              aria-hidden
                            >
                              {(c.provider_name ?? c.title).charAt(0).toUpperCase()}
                            </span>
                            <span className="min-w-0">
                              <span className="block truncate font-medium group-hover:text-accent-ink">
                                {c.title}
                              </span>
                              <span className="block truncate text-sm text-muted">
                                {[c.contract_type_name, c.status !== "active" ? STATUS_LABELS[c.status] : null]
                                  .filter(Boolean)
                                  .join(", ") || "ohne Vertragsart"}
                              </span>
                              {/* Compact details on phones */}
                              <span className="mt-1 flex items-center justify-between gap-3 text-sm md:hidden">
                                <DeadlineCell c={c} />
                                <span className="tabular font-medium">{formatMoney(c.monthly_cost)}</span>
                              </span>
                            </span>
                          </Link>
                        </td>
                        {columns.map((col) => (
                          <td
                            key={col}
                            className={`hidden px-4 py-3.5 text-sm md:table-cell ${
                              COLUMNS[col].align === "right" ? "text-right" : ""
                            }`}
                          >
                            {COLUMNS[col].render(c)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                ))}
              </table>
            )}
          </div>
          {filtered.length > 0 && (
            <p className="mt-3 text-right text-sm text-muted">
              {filtered.length} {filtered.length === 1 ? "Vertrag" : "Verträge"}, zusammen{" "}
              <span className="tabular font-medium text-ink">{formatMoney(sum(filtered))}</span> pro Monat
            </p>
          )}
        </>
      )}
    </>
  );
}
