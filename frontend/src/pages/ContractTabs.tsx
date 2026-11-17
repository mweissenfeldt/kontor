import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, CircleCheck, Clock, Trash2, TrendingDown, TrendingUp, X } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";

import { del, post, put, type Session } from "../api";
import { Select, TextInput } from "../components/form";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { useDeadlines, useHistory } from "../queries";
import { CancellationStatus } from "./CancellationDialog";
import {
  type Contract,
  DEADLINE_KIND_LABELS,
  type DeadlineKind,
  DECISION_LABELS,
  type DecisionKind,
  FIELD_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  type Price,
  PRICE_KIND_LABELS,
  type PriceKind,
} from "../types";

const INTERVALS = [
  { value: "1", label: "Monat" },
  { value: "3", label: "Quartal" },
  { value: "6", label: "Halbjahr" },
  { value: "12", label: "Jahr" },
];

const today = () => new Date().toISOString().slice(0, 10);

function useContractSaved() {
  const client = useQueryClient();
  return (saved: Contract) => {
    client.setQueryData(["contracts", saved.id], saved);
    client.invalidateQueries({ queryKey: ["contracts"], exact: true });
    client.invalidateQueries({ queryKey: ["history", saved.id] });
  };
}

// --- decision ------------------------------------------------------------------------

const DECISION_STYLE: Record<DecisionKind, string> = {
  keep: "bg-ok-soft text-ok",
  cancel: "bg-urgent-soft text-urgent",
  later: "bg-soon-soft text-[#8a5b07]",
};

export function DecisionBox({
  contract,
  session,
  intro,
}: {
  contract: Contract;
  session: Session;
  intro?: ReactNode;
}) {
  const onSaved = useContractSaved();
  const [choice, setChoice] = useState<DecisionKind | null>(null);
  const [note, setNote] = useState("");
  const [followUp, setFollowUp] = useState("");
  const decide = useMutation({
    mutationFn: () =>
      post<Contract>(`/contracts/${contract.id}/decisions`, {
        decision: choice,
        note: note || null,
        follow_up_on: followUp || null,
      }),
    onSuccess: (saved) => {
      onSaved(saved);
      setChoice(null);
      setNote("");
      setFollowUp("");
    },
  });
  const current = contract.decision;

  function submit(e: FormEvent) {
    e.preventDefault();
    decide.mutate();
  }

  return (
    <section className="mb-6 rounded-[var(--radius-panel)] border border-line bg-surface p-5">
      {intro && <div className="mb-4 border-b border-line pb-4">{intro}</div>}
      <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1">
          <p className="text-[13px] text-muted">Entscheidung</p>
          {current ? (
            <p className="mt-1 flex flex-wrap items-center gap-2 text-[15px]">
              <span className={`rounded-full px-2.5 py-0.5 text-sm font-medium ${DECISION_STYLE[current.decision]}`}>
                {DECISION_LABELS[current.decision]}
              </span>
              <span className="text-muted">
                am {formatDate(current.decided_on)}
                {current.decided_by_name && ` von ${current.decided_by_name}`}
                {current.follow_up_on && `, Wiedervorlage ${formatDate(current.follow_up_on)}`}
              </span>
            </p>
          ) : (
            <p className="mt-1 text-[15px]">Noch nicht entschieden.</p>
          )}
          {current?.note && <p className="mt-1 text-sm text-muted">„{current.note}“</p>}
        </div>
        {contract.can_edit && (
          <div className="flex flex-wrap gap-2">
            {(Object.keys(DECISION_LABELS) as DecisionKind[]).map((kind) => (
              <button
                key={kind}
                onClick={() => setChoice(choice === kind ? null : kind)}
                className={`rounded-full border px-3.5 py-1.5 text-sm transition-colors ${
                  choice === kind
                    ? "border-ink bg-ink text-white"
                    : "border-line bg-surface hover:border-muted/40"
                }`}
              >
                {DECISION_LABELS[kind]}
              </button>
            ))}
          </div>
        )}
      </div>
      {choice && (
        <form onSubmit={submit} className="mt-4 grid gap-3 border-t border-line pt-4 sm:grid-cols-[1fr_180px_auto] sm:items-end">
          <TextInput label="Begründung (optional)" value={note} onChange={setNote} />
          <TextInput label="Wiedervorlage (optional)" type="date" value={followUp} onChange={setFollowUp} />
          <Button type="submit" disabled={decide.isPending}>
            {DECISION_LABELS[choice]} festhalten
          </Button>
          <div className="sm:col-span-3">
            <ErrorText error={decide.error} />
          </div>
        </form>
      )}
      {(contract.status === "active" || contract.status === "cancelled" || contract.cancellation_sent_on) && (
        <CancellationStatus contract={contract} session={session} />
      )}
    </section>
  );
}

// --- prices ----------------------------------------------------------------------------

/** Change against the previous price of the same kind, normalised to a month. */
function priceChanges(prices: Price[]): Map<string, number> {
  const result = new Map<string, number>();
  const byKind = new Map<string, Price[]>();
  for (const p of [...prices].sort((a, b) => a.valid_from.localeCompare(b.valid_from))) {
    byKind.set(p.kind, [...(byKind.get(p.kind) ?? []), p]);
  }
  for (const list of byKind.values()) {
    list.forEach((p, i) => {
      if (i === 0) return;
      const prev = list[i - 1];
      const before = Number(prev.amount) / prev.interval_months;
      const now = Number(p.amount) / p.interval_months;
      if (before > 0) result.set(p.id, ((now - before) / before) * 100);
    });
  }
  return result;
}

export function PricesTab({ contract }: { contract: Contract }) {
  const client = useQueryClient();
  const onSaved = useContractSaved();
  const [price, setPrice] = useState({
    valid_from: today(),
    amount: "",
    interval_months: 1,
    kind: "premium" as PriceKind,
  });
  const add = useMutation({
    mutationFn: () => post<Contract>(`/contracts/${contract.id}/prices`, price),
    onSuccess: (saved) => {
      onSaved(saved);
      setPrice((p) => ({ ...p, amount: "" }));
    },
  });
  const remove = useMutation({
    mutationFn: (priceId: string) => del(`/contracts/${contract.id}/prices/${priceId}`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["contracts"] }),
  });
  const changes = priceChanges(contract.prices);

  return (
    <Card title="Preisverlauf" description="Neuester Preis zuerst. Erhöhungen sind markiert.">
      {contract.prices.length === 0 ? (
        <p className="mb-5 text-sm text-muted">Noch kein Preis erfasst.</p>
      ) : (
        <ul className="mb-6 divide-y divide-line">
          {contract.prices.map((p) => {
            const change = changes.get(p.id);
            return (
              <li key={p.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3">
                <span className="w-28 text-sm text-muted">ab {formatDate(p.valid_from)}</span>
                <span className="flex-1 text-sm">{PRICE_KIND_LABELS[p.kind]}</span>
                {change !== undefined && Math.abs(change) >= 0.05 && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                      change > 0 ? "bg-urgent-soft text-urgent" : "bg-ok-soft text-ok"
                    }`}
                  >
                    {change > 0 ? <TrendingUp className="h-3.5 w-3.5" /> : <TrendingDown className="h-3.5 w-3.5" />}
                    {change > 0 ? "+" : ""}
                    {change.toLocaleString("de-DE", { maximumFractionDigits: 1 })} %
                  </span>
                )}
                <span className="tabular text-right font-medium">
                  {formatMoney(p.amount)}
                  <span className="font-normal text-muted">
                    {" "}
                    / {INTERVALS.find((i) => Number(i.value) === p.interval_months)?.label ?? `${p.interval_months} Monate`}
                  </span>
                </span>
                {contract.can_edit && (
                  <button
                    onClick={() => remove.mutate(p.id)}
                    aria-label="Preisstand entfernen"
                    className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-urgent"
                  >
                    <Trash2 className="h-4 w-4" strokeWidth={1.75} />
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {contract.can_edit && (
        <form
          className="grid items-end gap-3 rounded-[var(--radius-control)] bg-canvas p-4 sm:grid-cols-[150px_1fr_130px_150px_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate();
          }}
        >
          <TextInput label="gültig ab" type="date" value={price.valid_from} onChange={(v) => setPrice({ ...price, valid_from: v })} />
          <TextInput label="Betrag in €" type="number" required value={price.amount} onChange={(v) => setPrice({ ...price, amount: v })} />
          <Select label="je" value={String(price.interval_months)} onChange={(v) => setPrice({ ...price, interval_months: Number(v ?? 1) })} options={INTERVALS} />
          <Select
            label="Art"
            value={price.kind}
            onChange={(v) => setPrice({ ...price, kind: (v ?? "premium") as PriceKind })}
            options={Object.entries(PRICE_KIND_LABELS).map(([value, label]) => ({ value, label }))}
          />
          <Button type="submit" variant="secondary" disabled={add.isPending}>
            Neuer Preis
          </Button>
        </form>
      )}
      <ErrorText error={add.error} />
    </Card>
  );
}

// --- deadlines ---------------------------------------------------------------------------

export function DeadlinesTab({ contract }: { contract: Contract }) {
  const client = useQueryClient();
  const open = useDeadlines("open");
  const done = useDeadlines("done");
  const [form, setForm] = useState({ kind: "inspection" as DeadlineKind, due_date: "", rule: "" });
  const items = [...(open.data ?? []), ...(done.data ?? [])]
    .filter((d) => d.contract_id === contract.id)
    .sort((a, b) => a.due_date.localeCompare(b.due_date));
  const refresh = () => client.invalidateQueries({ queryKey: ["deadlines"] });
  const add = useMutation({
    mutationFn: () => post(`/contracts/${contract.id}/deadlines`, { ...form, rule: form.rule || null }),
    onSuccess: () => {
      refresh();
      setForm({ kind: "inspection", due_date: "", rule: "" });
    },
  });
  const setStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => put(`/deadlines/${id}`, { status }),
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: (id: string) => del(`/deadlines/${id}`), onSuccess: refresh });

  return (
    <Card title="Termine" description="Kündigungsfrist wird berechnet; weitere Termine wie TÜV oder Wartung trägst du selbst ein.">
      {items.length === 0 ? (
        <p className="mb-5 text-sm text-muted">Keine Termine. Mit Beginn und Kündigungsfrist erscheint hier die Kündigungsfrist.</p>
      ) : (
        <ul className="mb-6 divide-y divide-line">
          {items.map((d) => (
            <li key={d.id} className={`flex flex-wrap items-center gap-x-4 gap-y-1 py-3 ${d.status !== "open" ? "opacity-60" : ""}`}>
              <span className="tabular w-28 text-sm font-medium">{formatDate(d.due_date)}</span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium">
                  {DEADLINE_KIND_LABELS[d.kind]}
                  {d.is_calculated && <span className="ml-2 text-xs font-normal text-muted">berechnet</span>}
                </span>
                {d.rule && <span className="block text-xs text-muted">{d.rule}</span>}
              </span>
              {d.status === "done" && (
                <span className="inline-flex items-center gap-1 text-xs text-ok">
                  <CircleCheck className="h-3.5 w-3.5" /> erledigt
                </span>
              )}
              {d.can_edit && (
                <span className="flex gap-1">
                  <button
                    onClick={() => setStatus.mutate({ id: d.id, status: d.status === "open" ? "done" : "open" })}
                    title={d.status === "open" ? "Als erledigt markieren" : "Wieder öffnen"}
                    aria-label={d.status === "open" ? "Als erledigt markieren" : "Wieder öffnen"}
                    className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-ok"
                  >
                    {d.status === "open" ? <Check className="h-4 w-4" /> : <X className="h-4 w-4" />}
                  </button>
                  {!d.is_calculated && (
                    <button
                      onClick={() => remove.mutate(d.id)}
                      aria-label="Termin löschen"
                      className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-urgent"
                    >
                      <Trash2 className="h-4 w-4" strokeWidth={1.75} />
                    </button>
                  )}
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
      {contract.can_edit && (
        <form
          className="grid items-end gap-3 rounded-[var(--radius-control)] bg-canvas p-4 sm:grid-cols-[200px_160px_1fr_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate();
          }}
        >
          <Select
            label="Art"
            value={form.kind}
            onChange={(v) => setForm({ ...form, kind: (v ?? "inspection") as DeadlineKind })}
            options={Object.entries(DEADLINE_KIND_LABELS)
              .filter(([k]) => k !== "cancellation")
              .map(([value, label]) => ({ value, label }))}
          />
          <TextInput label="Datum" type="date" required value={form.due_date} onChange={(v) => setForm({ ...form, due_date: v })} />
          <TextInput label="Notiz" value={form.rule} onChange={(v) => setForm({ ...form, rule: v })} />
          <Button type="submit" variant="secondary" disabled={add.isPending}>
            Termin hinzufügen
          </Button>
        </form>
      )}
      <ErrorText error={add.error ?? remove.error} />
    </Card>
  );
}

// --- history -------------------------------------------------------------------------------

function shown(field: string, value: string): string {
  if (field === "decision") return DECISION_LABELS[value as DecisionKind] ?? value;
  return value;
}

export function HistoryTab({ contract }: { contract: Contract }) {
  const history = useHistory(contract.id);
  return (
    <Card title="Verlauf" description="Wer hat wann was geändert.">
      {(history.data ?? []).length === 0 ? (
        <p className="text-sm text-muted">Noch keine Änderungen.</p>
      ) : (
        <ol className="relative ml-2 space-y-4 border-l border-line pl-5">
          {history.data!.map((h, i) => (
            <li key={i} className="relative">
              <span className="absolute top-1.5 -left-[25px] h-2 w-2 rounded-full bg-accent ring-4 ring-surface" />
              <p className="text-sm">
                <span className="font-medium">{h.user_name ?? "Unbekannt"}</span>{" "}
                {h.field === null ? (
                  h.new_value === "angelegt" ? "hat den Vertrag angelegt" : "hat den Vertrag gelöscht"
                ) : (
                  <>
                    hat <span className="font-medium">{FIELD_LABELS[h.field] ?? h.field}</span> geändert
                    {h.new_value && !h.field.endsWith("_id") && h.field !== "custom_fields" && (
                      <span className="text-muted">
                        {" "}
                        {h.old_value ? `von „${shown(h.field, h.old_value)}“ ` : ""}auf „{shown(h.field, h.new_value)}“
                      </span>
                    )}
                  </>
                )}
              </p>
              <p className="flex items-center gap-1 text-xs text-muted">
                <Clock className="h-3 w-3" /> {formatDateTime(h.at)}
              </p>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}
