import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, FileUp, Landmark, Loader2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { post, type Session } from "../api";
import { Card, PageTitle } from "../components/Layout";
import { Button, EmptyState, ErrorText } from "../components/ui";
import { useContracts } from "../queries";
import { formatDate, formatMoney } from "../types";

const EVERY: Record<number, string> = { 1: "monatlich", 3: "vierteljährlich", 6: "halbjährlich", 12: "jährlich" };
const every = (n: number | null) => (n ? (EVERY[n] ?? `alle ${n} Monate`) : "–");

interface BankFile {
  filename: string;
  content: string;
}

interface Booking {
  booked_on: string;
  amount: string;
  counterparty: string;
  creditor_id: string | null;
  mandate_reference: string | null;
}

interface PriceProposal {
  valid_from: string;
  amount: string;
  interval_months: number;
  kind: string;
}

interface Suggestion {
  contract_id: string;
  title: string;
  status: string;
  can_edit: boolean;
  methods: string[];
  count: number;
  first_booking: string;
  last_booking: string;
  last_amount: string;
  expected_payment: string | null;
  amount_differs: boolean;
  current_frequency: number | null;
  proposed_frequency: number | null;
  current_due_date: string | null;
  proposed_due_date: string | null;
  current_mandate: string | null;
  proposed_mandate: string | null;
  proposed_creditor_id: string | null;
  price: PriceProposal | null;
  price_note: string | null;
  after_cancellation: number;
  bookings: Booking[];
}

interface Recurring {
  key: string;
  counterparty: string;
  count: number;
  every_months: number | null;
  last_booking: string;
  last_amount: string;
  mandate_reference: string | null;
}

interface Analysis {
  files: { filename: string; transactions: number; first: string | null; last: string | null }[];
  transactions: number;
  debits: number;
  matched: number;
  suggestions: Suggestion[];
  unmatched: Recurring[];
}

type Field = "frequency" | "due" | "mandate" | "creditor" | "price";
interface Choice {
  include: boolean;
  fields: Record<Field, boolean>;
}

/** Bank exports are UTF-8 (DKB, C24) or, in older exports, Latin-1. */
async function readFile(file: File): Promise<BankFile> {
  const bytes = await file.arrayBuffer();
  let content: string;
  try {
    content = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    content = new TextDecoder("windows-1252").decode(bytes);
  }
  return { filename: file.name, content };
}

function defaults(s: Suggestion): Choice {
  const sure = !(s.methods.length === 1 && s.methods[0] === "Name");
  return {
    include: s.can_edit,
    fields: {
      frequency: s.proposed_frequency !== null,
      due: s.proposed_due_date !== null,
      mandate: s.proposed_mandate !== null && !s.current_mandate,
      creditor: s.proposed_creditor_id !== null,
      price: s.price !== null && (s.expected_payment === null || sure),
    },
  };
}

/** Kontoabgleich: read bank exports, review proposals per contract, apply the chosen ones. */
export function BankPage({ session }: { session: Session }) {
  const client = useQueryClient();
  const contracts = useContracts();
  const [files, setFiles] = useState<BankFile[]>([]);
  const [assignments, setAssignments] = useState<Record<string, string>>({});
  const [choices, setChoices] = useState<Record<string, Choice>>({});
  const [done, setDone] = useState<{ contracts: number; bookings_saved: number } | null>(null);

  const analyze = useMutation({
    mutationFn: (vars: { files: BankFile[]; assignments: Record<string, string> }) => post<Analysis>("/bank/analyze", vars),
    onSuccess: (result) => {
      setChoices((prev) => Object.fromEntries(result.suggestions.map((s) => [s.contract_id, prev[s.contract_id] ?? defaults(s)])));
    },
  });
  const data = analyze.data;

  const apply = useMutation({
    mutationFn: () => {
      const items = (data?.suggestions ?? [])
        .filter((s) => s.can_edit && choices[s.contract_id]?.include)
        .map((s) => {
          const f = choices[s.contract_id].fields;
          return {
            contract_id: s.contract_id,
            payment_frequency_months: f.frequency ? s.proposed_frequency : null,
            payment_due_date: f.due ? s.proposed_due_date : null,
            mandate_reference: f.mandate ? s.proposed_mandate : null,
            creditor_id: f.creditor ? s.proposed_creditor_id : null,
            price: f.price ? s.price : null,
            amount_differs: s.amount_differs,
            bookings: s.bookings.map((b) => ({
              booked_on: b.booked_on,
              amount: b.amount,
              creditor_id: b.creditor_id,
              mandate_reference: b.mandate_reference,
            })),
          };
        });
      return post<{ contracts: number; bookings_saved: number }>("/bank/apply", { items });
    },
    onSuccess: (result) => {
      setDone(result);
      client.invalidateQueries({ queryKey: ["contracts"] });
      client.invalidateQueries({ queryKey: ["payments"] });
      analyze.mutate({ files, assignments });
    },
  });

  async function pick(list: FileList | null) {
    if (!list || list.length === 0) return;
    const read = await Promise.all([...list].map(readFile));
    setFiles(read);
    setDone(null);
    setAssignments({});
    setChoices({});
    analyze.mutate({ files: read, assignments: {} });
  }

  function assign(key: string, contractId: string) {
    const next = { ...assignments, [key]: contractId };
    setAssignments(next);
    analyze.mutate({ files, assignments: next });
  }

  const setChoice = (id: string, change: Partial<Choice> | { field: Field; value: boolean }) =>
    setChoices((prev) => {
      const current = prev[id];
      if ("field" in change) return { ...prev, [id]: { ...current, fields: { ...current.fields, [change.field]: change.value } } };
      return { ...prev, [id]: { ...current, ...change } };
    });

  if (session.user.role === "restricted") {
    return (
      <>
        <PageTitle>Kontoabgleich</PageTitle>
        <EmptyState icon={Landmark} title="Nur für Verwalter und Mitglieder">
          Den Kontoabgleich können Verwalter und Mitglieder nutzen.
        </EmptyState>
      </>
    );
  }

  const selected = (data?.suggestions ?? []).filter((s) => s.can_edit && choices[s.contract_id]?.include).length;
  const contractOptions = (contracts.data ?? [])
    .filter((c) => c.status !== "ended")
    .sort((a, b) => a.title.localeCompare(b.title, "de"));

  return (
    <>
      <PageTitle description="Umsätze aus dem Online-Banking einlesen: Kontor erkennt die Abbuchungen deiner Verträge und schlägt Zahlungsweise, Fälligkeit und Preis vor.">
        Kontoabgleich
      </PageTitle>

      <Card title="Umsätze einlesen">
        <div className="space-y-3 text-sm">
          <p className="text-muted">
            Im Online-Banking die Umsätze als CSV-Datei exportieren, am besten die <strong className="font-medium text-ink">letzten 13 Monate</strong>, damit
            auch jährliche Zahlungen dabei sind. Kontor liest DKB und C24 sowie die meisten anderen Banken. Mehrere Dateien (etwa beide Konten) auf
            einmal auswählen.
          </p>
          <p className="text-muted">
            Die Umsätze bleiben in Kontor. Gespeichert werden nur Abbuchungen, die du einem Vertrag zuordnest und übernimmst; alles andere wird
            verworfen.
          </p>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-[var(--radius-control)] bg-accent px-4 py-2.5 font-medium text-white hover:bg-accent-ink">
            <FileUp className="h-4 w-4" />
            CSV-Dateien auswählen
            <input type="file" multiple accept=".csv,text/csv" className="sr-only" onChange={(e) => pick(e.target.files)} />
          </label>
          {analyze.isPending && (
            <p className="flex items-center gap-2 text-muted">
              <Loader2 className="h-4 w-4 animate-spin" /> Umsätze werden abgeglichen …
            </p>
          )}
          <ErrorText error={analyze.error} />
          {data && (
            <ul className="space-y-0.5 text-muted">
              {data.files.map((f) => (
                <li key={f.filename}>
                  {f.filename}: {f.transactions} Umsätze{f.first && f.last ? `, ${formatDate(f.first)} bis ${formatDate(f.last)}` : ""}
                </li>
              ))}
              <li className="text-ink">
                {data.debits} Abbuchungen, davon {data.matched} einem Vertrag zugeordnet.
              </li>
            </ul>
          )}
        </div>
      </Card>

      {done && (
        <p className="mt-4 flex items-center gap-2 rounded-[var(--radius-control)] bg-ok-soft px-4 py-3 text-sm text-ok">
          <Check className="h-4 w-4" />
          {done.contracts === 1 ? "1 Vertrag aktualisiert" : `${done.contracts} Verträge aktualisiert`}, {done.bookings_saved} Buchungen gespeichert.
        </p>
      )}

      {data && (
        <div className="mt-6 space-y-6">
          <Card
            title="Vorschläge je Vertrag"
            description="Angehakt wird übernommen; was schon so in Kontor steht, erscheint nicht. Bei „erkannt über Name“ bitte kurz prüfen, ob der Vertrag stimmt."
          >
            {data.suggestions.length === 0 ? (
              <p className="text-sm text-muted">Keine Abbuchung passte zu einem Vertrag. Unten kannst du Abbuchungen von Hand zuordnen.</p>
            ) : (
              <ul className="divide-y divide-line">
                {data.suggestions.map((s) => (
                  <SuggestionRow key={s.contract_id} s={s} choice={choices[s.contract_id]} onChange={(c) => setChoice(s.contract_id, c)} />
                ))}
              </ul>
            )}
            {data.suggestions.length > 0 && (
              <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-line pt-4">
                <Button onClick={() => apply.mutate()} disabled={selected === 0 || apply.isPending}>
                  {selected === 1 ? "1 Vertrag übernehmen" : `${selected} Verträge übernehmen`}
                </Button>
                <ErrorText error={apply.error} />
              </div>
            )}
          </Card>

          {data.unmatched.length > 0 && (
            <Card
              title="Wiederkehrende Abbuchungen ohne Vertrag"
              description="Lastschriften oder regelmäßige Zahlungen ohne Vertrag. Nach dem Zuordnen erscheinen sie oben als Vorschlag; hat die Abbuchung eine Mandatsreferenz, erkennt Kontor sie künftig von selbst."
            >
              <ul className="divide-y divide-line text-sm">
                {data.unmatched.map((u) => (
                  <li key={u.key} className="grid gap-2 py-3 sm:grid-cols-[minmax(0,1fr)_auto_16rem] sm:items-center">
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{u.counterparty}</span>
                      <span className="block text-xs text-muted">
                        {u.count === 1 ? "1 Abbuchung" : `${u.count} Abbuchungen`}, {every(u.every_months)}, zuletzt {formatDate(u.last_booking)}
                        {u.mandate_reference && ` · Mandat ${u.mandate_reference}`}
                      </span>
                    </span>
                    <span className="tabular font-medium sm:text-right">{formatMoney(u.last_amount)}</span>
                    <select
                      aria-label={`${u.counterparty} einem Vertrag zuordnen`}
                      value={assignments[u.key] ?? ""}
                      onChange={(e) => e.target.value && assign(u.key, e.target.value)}
                      className="w-full rounded-[var(--radius-control)] border border-line bg-surface px-2.5 py-2 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
                    >
                      <option value="">Einem Vertrag zuordnen …</option>
                      {contractOptions.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.title}
                        </option>
                      ))}
                    </select>
                  </li>
                ))}
              </ul>
              <p className="mt-3 text-sm text-muted">
                Kein passender Vertrag?{" "}
                <Link to="/vertraege/neu" className="text-accent-ink underline underline-offset-4">
                  Neuen Vertrag anlegen
                </Link>{" "}
                und die Datei danach noch einmal einlesen.
              </p>
            </Card>
          )}
        </div>
      )}
    </>
  );
}

function SuggestionRow({ s, choice, onChange }: { s: Suggestion; choice?: Choice; onChange: (c: Partial<Choice> | { field: Field; value: boolean }) => void }) {
  if (!choice) return null;
  const off = !choice.include || !s.can_edit;
  const rows: { field: Field; label: string; value: string; was?: string }[] = [];
  if (s.proposed_frequency) rows.push({ field: "frequency", label: "Zahlungsweise", value: every(s.proposed_frequency), was: every(s.current_frequency) });
  if (s.proposed_due_date)
    rows.push({ field: "due", label: "Fällig am", value: formatDate(s.proposed_due_date), was: s.current_due_date ? formatDate(s.current_due_date) : "–" });
  if (s.proposed_mandate) rows.push({ field: "mandate", label: "Mandatsreferenz", value: s.proposed_mandate, was: s.current_mandate ?? "–" });
  if (s.proposed_creditor_id) rows.push({ field: "creditor", label: "Gläubiger-ID beim Anbieter", value: s.proposed_creditor_id });
  if (s.price)
    rows.push({
      field: "price",
      label: "Neuer Preis",
      value: `${formatMoney(s.price.amount)} ${every(s.price.interval_months)} ab ${formatDate(s.price.valid_from)}`,
      was: s.expected_payment ? formatMoney(s.expected_payment) : "kein Preis",
    });

  return (
    <li className="py-4">
      <div className="flex items-start gap-3">
        <input
          type="checkbox"
          aria-label={`${s.title} übernehmen`}
          checked={choice.include}
          disabled={!s.can_edit}
          onChange={(e) => onChange({ include: e.target.checked })}
          className="mt-1 h-[18px] w-[18px] shrink-0 accent-[var(--color-accent)]"
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline justify-between gap-x-3">
            <Link to={`/vertraege/${s.contract_id}`} className="font-medium hover:text-accent-ink">
              {s.title}
            </Link>
            <span className="tabular text-sm">
              {formatMoney(s.last_amount)} am {formatDate(s.last_booking)}
            </span>
          </div>
          <p className="text-xs text-muted">
            {s.count === 1 ? "1 Abbuchung" : `${s.count} Abbuchungen`} seit {formatDate(s.first_booking)} · erkannt über {s.methods.join(", ")}
          </p>
          {!s.can_edit && <p className="mt-1 text-xs text-muted">Diesen Vertrag darfst du nicht bearbeiten.</p>}
          {s.after_cancellation > 0 && (
            <p className="mt-2 flex items-start gap-2 rounded-[var(--radius-control)] bg-urgent-soft px-3 py-2 text-sm text-urgent">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              Bucht nach dem Kündigungstermin weiter ({s.after_cancellation} {s.after_cancellation === 1 ? "Abbuchung" : "Abbuchungen"}).
            </p>
          )}
          {s.amount_differs && !s.price && (
            <p className="mt-2 text-sm text-[#7a5206]">
              Abbuchung {formatMoney(s.last_amount)} statt erwartet {formatMoney(s.expected_payment)}. {s.price_note}
            </p>
          )}
          {rows.length === 0 ? (
            <p className="mt-2 text-sm text-muted">Passt zu den Angaben in Kontor. Beim Übernehmen werden nur die Buchungen gespeichert.</p>
          ) : (
            <ul className={`mt-2 space-y-1 text-sm ${off ? "opacity-50" : ""}`}>
              {rows.map((r) => (
                <li key={r.field}>
                  <label className="flex items-start gap-2">
                    <input
                      type="checkbox"
                      checked={choice.fields[r.field]}
                      disabled={off}
                      onChange={(e) => onChange({ field: r.field, value: e.target.checked })}
                      className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-accent)]"
                    />
                    <span>
                      <span className="text-muted">{r.label}:</span> <span className="font-medium">{r.value}</span>
                      {r.was !== undefined && <span className="text-muted"> (bisher {r.was})</span>}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </li>
  );
}
