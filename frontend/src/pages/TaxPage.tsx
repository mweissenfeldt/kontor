import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Lightbulb, Printer, ReceiptText } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { api, post } from "../api";
import { Card, PageTitle } from "../components/Layout";
import { Button, EmptyState, ErrorText } from "../components/ui";
import { formatMoney, type TaxOverview, type TaxRow } from "../types";

const thisYear = new Date().getFullYear();
const YEARS = [thisYear, thisYear - 1, thisYear - 2, thisYear - 3];

function Source({ row }: { row: TaxRow }) {
  const parts: string[] = [];
  if (row.from_bank) parts.push(row.calculated ? `${row.from_bank}× Konto` : "laut Konto");
  if (row.calculated) parts.push(row.from_bank ? `${row.calculated}× berechnet` : "berechnet");
  if (row.estimated_without_schedule) parts.push("ohne Fälligkeit geschätzt");
  if (row.projected) parts.push(`${row.projected} Zahlung${row.projected === 1 ? "" : "en"} noch offen`);
  return <span className="text-xs text-muted">{parts.join(", ")}</span>;
}

/** Tax overview per year: paid amounts per category and person, for ELSTER. */
export function TaxPage() {
  const [params, setParams] = useSearchParams();
  const year = Number(params.get("jahr")) || thisYear - 1;
  const overview = useQuery({ queryKey: ["tax", year], queryFn: () => api<TaxOverview>(`/tax/${year}`) });
  const data = overview.data;

  return (
    <>
      <PageTitle description="Was ihr im Jahr für steuerlich relevante Verträge gezahlt habt, sortiert nach Anlage der Steuererklärung und Person.">
        Steuern
      </PageTitle>

      <div className="no-print mb-6 flex flex-wrap items-center gap-2">
        {YEARS.map((y) => (
          <button
            key={y}
            onClick={() => setParams({ jahr: String(y) }, { replace: true })}
            className={`rounded-full px-3.5 py-1.5 text-sm transition-colors ${
              y === year ? "bg-ink text-white" : "border border-line bg-surface text-muted hover:text-ink"
            }`}
          >
            {y}
          </button>
        ))}
        <span className="flex-1" />
        <a
          href={`/api/tax/${year}/csv`}
          className="inline-flex items-center gap-2 rounded-[var(--radius-control)] border border-line bg-surface px-3.5 py-2 text-sm font-medium hover:bg-canvas"
        >
          <Download className="h-4 w-4" /> CSV
        </a>
        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-2 rounded-[var(--radius-control)] border border-line bg-surface px-3.5 py-2 text-sm font-medium hover:bg-canvas"
        >
          <Printer className="h-4 w-4" /> Drucken
        </button>
      </div>

      <ErrorText error={overview.error} />
      {data && (
        <>
          <section className="mb-6 rounded-[var(--radius-panel)] border border-line bg-surface p-5">
            <p className="text-[13px] text-muted">Steuerlich relevant {year}</p>
            <p className="tabular mt-1 text-[26px] font-semibold tracking-tight">{formatMoney(data.total)}</p>
            <p className="mt-1 text-sm text-muted">
              {data.complete
                ? "Das Jahr ist abgeschlossen."
                : "Das Jahr läuft noch: Zahlungen bis Jahresende sind berechnet und können sich ändern."}{" "}
              Kontor stellt zusammen, was gezahlt wurde. Ob und in welcher Höhe es absetzbar ist, prüfst du in ELSTER; das ist keine
              Steuerberatung.
            </p>
          </section>

          {data.suggestions.length > 0 && <Suggestions data={data} year={year} />}

          {data.categories.length === 0 ? (
            <EmptyState icon={ReceiptText} title="Noch keine steuerrelevanten Verträge">
              Am Vertrag unter „Steuer“ eine Kategorie wählen, etwa „Vorsorgeaufwendungen“ für die Haftpflicht. Vorschläge stehen oben, sobald
              Kontor passende Verträge findet.
            </EmptyState>
          ) : (
            <div className="space-y-6">
              {data.categories.map((category) => (
                <Card key={category.key} title={category.label} description={`${category.form} · ${category.hint}`}>
                  <div className="space-y-5">
                    {category.persons.map((person) => (
                      <section key={person.person}>
                        <div className="flex items-baseline justify-between gap-3 border-b border-line pb-1.5">
                          <h3 className="text-sm font-semibold">{person.person}</h3>
                          <span className="tabular text-sm font-semibold">{formatMoney(person.total)}</span>
                        </div>
                        <ul className="divide-y divide-line">
                          {person.rows.map((row) => (
                            <li key={row.contract_id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-0.5 py-2 text-sm">
                              <span className="min-w-0">
                                <Link to={`/vertraege/${row.contract_id}`} className="block truncate font-medium hover:text-accent-ink">
                                  {row.title}
                                </Link>
                                <span className="block truncate text-xs text-muted">
                                  {[row.provider_name, row.contract_number && `Nr. ${row.contract_number}`].filter(Boolean).join(" · ")}
                                </span>
                              </span>
                              <span className="tabular text-right">
                                <span className="block font-medium">{formatMoney(row.deductible)}</span>
                                {row.share_percent !== 100 && (
                                  <span className="block text-xs text-muted">
                                    {row.share_percent} % von {formatMoney(row.paid)}
                                  </span>
                                )}
                              </span>
                              <span className="col-span-2 flex flex-wrap items-center gap-x-3">
                                <Source row={row} />
                                {row.documents > 0 && (
                                  <Link
                                    to={`/vertraege/${row.contract_id}?reiter=dokumente`}
                                    className="no-print inline-flex items-center gap-1 text-xs text-accent-ink hover:underline"
                                  >
                                    <FileText className="h-3 w-3" /> {row.documents === 1 ? "1 Beleg" : `${row.documents} Belege`}
                                  </Link>
                                )}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </section>
                    ))}
                    <p className="flex justify-between border-t border-line pt-2 text-sm font-semibold">
                      <span>Summe</span>
                      <span className="tabular">{formatMoney(category.total)}</span>
                    </p>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </>
  );
}

function Suggestions({ data, year }: { data: TaxOverview; year: number }) {
  const client = useQueryClient();
  const editable = data.suggestions.filter((s) => s.can_edit);
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(editable.map((s) => s.contract_id)));
  const apply = useMutation({
    mutationFn: () => post<{ changed: number }>("/tax/suggestions/apply", { contract_ids: [...chosen] }),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["tax", year] });
      client.invalidateQueries({ queryKey: ["contracts"] });
    },
  });
  const toggle = (id: string) =>
    setChosen((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className="no-print mb-6">
      <Card
        title="Vorschläge"
        description="Diese Verträge sind vermutlich steuerrelevant, haben aber noch keine Kategorie. Angehakte übernimmt Kontor; Anteile passt du danach am Vertrag an."
        action={<Lightbulb className="h-5 w-5 text-muted" strokeWidth={1.75} />}
      >
        <ul className="space-y-1.5 text-sm">
          {data.suggestions.map((s) => (
            <li key={s.contract_id}>
              <label className="flex items-start gap-2">
                <input
                  type="checkbox"
                  className="mt-0.5 h-4 w-4 accent-[var(--color-accent)]"
                  checked={chosen.has(s.contract_id)}
                  disabled={!s.can_edit}
                  onChange={() => toggle(s.contract_id)}
                />
                <span>
                  <span className="font-medium">{s.title}</span>
                  <span className="text-muted"> → {s.label}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
        <div className="mt-4 flex items-center gap-3">
          <Button onClick={() => apply.mutate()} disabled={chosen.size === 0 || apply.isPending}>
            {chosen.size === 1 ? "1 Vorschlag übernehmen" : `${chosen.size} Vorschläge übernehmen`}
          </Button>
          <ErrorText error={apply.error} />
        </div>
      </Card>
    </div>
  );
}
