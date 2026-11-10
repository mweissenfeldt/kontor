import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";

import { post } from "../api";
import { Select, TextInput } from "../components/form";
import { Card, PageTitle } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { useContractTypes } from "../queries";

interface Suggestion {
  contract_type_id: string | null;
  contract_type_name: string;
  provider_name: string | null;
  provider_exists: boolean;
  person_name: string | null;
  person_exists: boolean;
  contract_number: string | null;
  customer_number: string | null;
  payment_method: string | null;
  notes: string | null;
}

interface Row {
  index: number;
  name: string;
  price: string;
  currency: string;
  interval_months: number;
  monthly_cost: string;
  category: string | null;
  contract_id: string | null;
  contract_title: string | null;
  can_enrich: boolean;
  suggestion: Suggestion;
}

interface Choice {
  selected: boolean;
  contract_type_id: string | null;
  provider_name: string;
  person_name: string;
}

interface ImportResult {
  index: number;
  name: string;
  action: "create" | "enrich";
  contract_id: string;
}

const money = (value: string, currency: string) =>
  `${Number(value).toLocaleString("de-DE", { minimumFractionDigits: 2 })} ${currency}`;

const interval = (months: number) =>
  months === 1 ? "Monat" : months === 12 ? "Jahr" : `${months} Monate`;

function NewBadge() {
  return (
    <span className="ml-1 rounded bg-brass-soft px-1.5 py-0.5 text-[10px] font-medium uppercase">
      neu
    </span>
  );
}

export function WallosPage() {
  const client = useQueryClient();
  const types = useContractTypes();
  const [file, setFile] = useState<{ filename: string; content: string } | null>(null);
  const [choices, setChoices] = useState<Record<number, Choice>>({});
  const [results, setResults] = useState<ImportResult[] | null>(null);

  const compare = useMutation({
    mutationFn: (data: { filename: string; content: string }) =>
      post<Row[]>("/wallos/compare", data),
    onSuccess: (rows) => {
      setChoices(
        Object.fromEntries(
          rows.map((r) => [
            r.index,
            {
              selected: r.contract_id ? r.can_enrich : true,
              contract_type_id: r.suggestion.contract_type_id,
              provider_name: r.suggestion.provider_name ?? "",
              person_name: r.suggestion.person_name ?? "",
            },
          ]),
        ),
      );
    },
  });

  const rows = compare.data ?? [];
  const missing = rows.filter((r) => !r.contract_id);
  const captured = rows.filter((r) => r.contract_id);
  const selectedCount = rows.filter((r) => choices[r.index]?.selected).length;

  const importRows = useMutation({
    mutationFn: () =>
      post<ImportResult[]>("/wallos/import", {
        ...file,
        rows: rows
          .filter((r) => choices[r.index]?.selected)
          .map((r) => {
            const c = choices[r.index];
            return {
              index: r.index,
              action: r.contract_id ? "enrich" : "create",
              contract_type_id: c.contract_type_id,
              provider_name: c.provider_name || null,
              person_name: c.person_name || null,
            };
          }),
      }),
    onSuccess: (res) => {
      setResults(res);
      ["contracts", "providers", "persons"].forEach((key) =>
        client.invalidateQueries({ queryKey: [key] }),
      );
      if (file) compare.mutate(file);
    },
  });

  const update = (index: number, patch: Partial<Choice>) =>
    setChoices((c) => ({ ...c, [index]: { ...c[index], ...patch } }));
  const setAll = (list: Row[], selected: boolean) =>
    setChoices((c) => {
      const next = { ...c };
      for (const r of list) next[r.index] = { ...next[r.index], selected };
      return next;
    });

  const typeOptions = (types.data ?? []).map((t) => ({ value: t.id, label: t.name }));

  return (
    <>
      <PageTitle>Wallos-Abgleich</PageTitle>
      <Card>
        <p className="mb-3 text-sm text-ink-soft">
          In Wallos unter Profil den Export als CSV oder JSON herunterladen und hier auswählen.
          Kontor schlägt für jedes Abo Vertragsart, Anbieter, Person, Nummern, Zahlungsweg und
          Preis vor. Du prüfst die Vorschläge und übernimmst sie mit einem Klick; fehlende
          Anbieter und Personen werden dabei angelegt. Laufzeit und Frist kommen aus der
          Vertragsart; den Vertragsbeginn trägst du danach nach.
        </p>
        <input
          type="file"
          accept=".json,.csv,application/json,text/csv"
          className="text-sm"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            if (!f) return;
            const data = { filename: f.name, content: await f.text() };
            setFile(data);
            setResults(null);
            compare.mutate(data);
          }}
        />
        <div className="mt-3">
          <ErrorText error={compare.error} />
        </div>
      </Card>

      {results && (
        <div className="mt-4 rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-sm">
          <p className="font-medium">
            {results.filter((r) => r.action === "create").length} Verträge angelegt,{" "}
            {results.filter((r) => r.action === "enrich").length} ergänzt.
          </p>
          <p className="text-ink-soft">
            Die neuen Verträge stehen in der Übersicht unter „Pflege“, bis der Vertragsbeginn
            eingetragen ist.
          </p>
        </div>
      )}

      {compare.isSuccess && (
        <>
          <Section
            title={`Noch nicht in Kontor (${missing.length})`}
            rows={missing}
            onAll={(v) => setAll(missing, v)}
          >
            {missing.map((r) => (
              <RowCard key={r.index} row={r}>
                <Choose row={r} choice={choices[r.index]} update={update} label="übernehmen" />
                <div className="grid gap-3 sm:grid-cols-3">
                  <Select
                    label="Vertragsart"
                    value={choices[r.index]?.contract_type_id}
                    onChange={(v) => update(r.index, { contract_type_id: v })}
                    options={typeOptions}
                  />
                  <div>
                    <TextInput
                      label="Anbieter"
                      value={choices[r.index]?.provider_name}
                      onChange={(v) => update(r.index, { provider_name: v })}
                    />
                    {!r.suggestion.provider_exists && choices[r.index]?.provider_name && (
                      <span className="text-xs text-ink-soft">
                        wird angelegt <NewBadge />
                      </span>
                    )}
                  </div>
                  <div>
                    <TextInput
                      label="Vertragsnehmer"
                      value={choices[r.index]?.person_name}
                      onChange={(v) => update(r.index, { person_name: v })}
                    />
                    {!r.suggestion.person_exists && choices[r.index]?.person_name && (
                      <span className="text-xs text-ink-soft">
                        wird angelegt <NewBadge />
                      </span>
                    )}
                  </div>
                </div>
              </RowCard>
            ))}
          </Section>

          {captured.length > 0 && (
            <Section
              title={`Bereits erfasst (${captured.length})`}
              rows={captured.filter((r) => r.can_enrich)}
              onAll={(v) => setAll(captured.filter((r) => r.can_enrich), v)}
            >
              {captured.map((r) => (
                <RowCard key={r.index} row={r}>
                  <div className="flex flex-wrap items-center gap-3 text-sm">
                    <Link to={`/vertraege/${r.contract_id}`} className="text-emerald-700">
                      erfasst als „{r.contract_title}“
                    </Link>
                    {r.can_enrich ? (
                      <Choose
                        row={r}
                        choice={choices[r.index]}
                        update={update}
                        label="leere Felder aus Wallos ergänzen"
                      />
                    ) : (
                      <span className="text-ink-soft">vollständig</span>
                    )}
                  </div>
                </RowCard>
              ))}
            </Section>
          )}

          <div className="sticky bottom-0 mt-4 flex items-center gap-3 border-t border-line bg-paper py-3">
            <Button
              className="sm:w-auto sm:px-8"
              disabled={selectedCount === 0 || importRows.isPending}
              onClick={() => importRows.mutate()}
            >
              {importRows.isPending ? "Übernehme …" : `${selectedCount} übernehmen`}
            </Button>
            <ErrorText error={importRows.error} />
          </div>
        </>
      )}
    </>
  );
}

function Section({
  title,
  rows,
  onAll,
  children,
}: {
  title: string;
  rows: Row[];
  onAll: (selected: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-6">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="font-semibold">{title}</h2>
        {rows.length > 0 && (
          <div className="flex gap-3 text-xs">
            <button className="underline" onClick={() => onAll(true)}>
              alle
            </button>
            <button className="underline" onClick={() => onAll(false)}>
              keine
            </button>
          </div>
        )}
      </div>
      <div className="space-y-2">{children}</div>
    </section>
  );
}

function RowCard({ row, children }: { row: Row; children: React.ReactNode }) {
  const s = row.suggestion;
  return (
    <div className="rounded-xl border border-line bg-white p-4">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4">
        <p className="font-medium">{row.name}</p>
        <p className="text-sm tabular-nums">
          {money(row.price, row.currency)} / {interval(row.interval_months)}
        </p>
      </div>
      <p className="mb-3 text-xs text-ink-soft">
        {[
          s.contract_number && `Nr. ${s.contract_number}`,
          s.customer_number && `Kd.-Nr. ${s.customer_number}`,
          s.payment_method,
          row.category,
        ]
          .filter(Boolean)
          .join(" · ") || "keine weiteren Angaben"}
      </p>
      {children}
    </div>
  );
}

function Choose({
  row,
  choice,
  update,
  label,
}: {
  row: Row;
  choice: Choice | undefined;
  update: (index: number, patch: Partial<Choice>) => void;
  label: string;
}) {
  return (
    <label className="mb-3 flex items-center gap-2 text-sm">
      <input
        type="checkbox"
        checked={choice?.selected ?? false}
        onChange={(e) => update(row.index, { selected: e.target.checked })}
      />
      {label}
    </label>
  );
}
