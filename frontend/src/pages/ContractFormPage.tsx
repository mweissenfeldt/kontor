import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, Info, PiggyBank } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { ApiError, del, post, put, type Session } from "../api";
import { Checkbox, Select, TextArea, TextInput, toNumber, toText } from "../components/form";
import { Card, PageTitle } from "../components/Layout";
import { daysPhrase, TrafficLight } from "../components/TrafficLight";
import { Button, ErrorText } from "../components/ui";
import { DeadlinesTab, DecisionBox, HistoryTab, PricesTab } from "./ContractTabs";
import { DocumentsTab } from "./DocumentsTab";
import { useContract, useContractTypes, useObjects, usePersons, useProviders } from "../queries";
import {
  type Contract,
  type ContractInput,
  emptyContract,
  type FieldDefinition,
  formatDate,
  formatMoney,
  STATUS_LABELS,
  TAX_CATEGORIES,
  type TaxCategory,
} from "../types";
import { NewContractTypeInline } from "./ContractTypesPanel";

const NOTICE_UNITS = [
  { value: "days", label: "Tage" },
  { value: "weeks", label: "Wochen" },
  { value: "months", label: "Monate" },
];
const NOTICE_BASES = [
  { value: "term_end", label: "zum Laufzeitende" },
  { value: "month_end", label: "zum Monatsende" },
  { value: "quarter_end", label: "zum Quartalsende" },
  { value: "anytime", label: "jederzeit" },
  { value: "none", label: "nicht kündbar (Steuer, Gebühr)" },
];
const FREQUENCIES = [
  { value: "1", label: "monatlich" },
  { value: "3", label: "vierteljährlich" },
  { value: "6", label: "halbjährlich" },
  { value: "12", label: "jährlich" },
];

type Tab = "details" | "prices" | "deadlines" | "history" | "documents";

const TABS: { id: Tab; label: string }[] = [
  { id: "details", label: "Angaben" },
  { id: "prices", label: "Preise" },
  { id: "deadlines", label: "Termine" },
  { id: "history", label: "Verlauf" },
  { id: "documents", label: "Dokumente" },
];

function toInput(c: Contract): ContractInput {
  const input = emptyContract();
  for (const key of Object.keys(input) as (keyof ContractInput)[]) {
    (input as unknown as Record<string, unknown>)[key] = c[key];
  }
  return input;
}

export function ContractFormPage({ session }: { session: Session }) {
  const { id } = useParams();
  const isNew = !id;
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();

  const contract = useContract(id);
  const types = useContractTypes();
  const persons = usePersons();
  const providers = useProviders();
  const objects = useObjects();

  const [form, setForm] = useState<ContractInput>(() => ({
    ...emptyContract(),
    title: search.get("title") ?? "",
  }));
  useEffect(() => {
    if (contract.data) setForm(toInput(contract.data));
  }, [contract.data]);

  const readOnly = !isNew && contract.data ? !contract.data.can_edit : false;
  const [tab, setTab] = useState<Tab>("details");
  const set = <K extends keyof ContractInput>(key: K, value: ContractInput[K]) =>
    setForm((f) => ({ ...f, [key]: value }));
  const selectedType = types.data?.find((t) => t.id === form.contract_type_id);

  function chooseType(typeId: string | null) {
    const type = types.data?.find((t) => t.id === typeId);
    setForm((f) => {
      const next = { ...f, contract_type_id: typeId };
      // Suggest the type's default terms for fields that are still empty.
      if (type && isNew && f.notice_amount === null) Object.assign(next, type.default_terms);
      return next;
    });
  }

  const save = useMutation({
    mutationFn: () =>
      isNew ? post<Contract>("/contracts", form) : put<Contract>(`/contracts/${id}`, form),
    onSuccess: (saved) => {
      client.invalidateQueries({ queryKey: ["contracts"] });
      client.setQueryData(["contracts", saved.id], saved);
      if (isNew) navigate(`/vertraege/${saved.id}`, { replace: true });
    },
  });
  const remove = useMutation({
    mutationFn: () => del(`/contracts/${id}`),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["contracts"] });
      navigate("/vertraege");
    },
  });
  const fieldErrors = save.error instanceof ApiError ? save.error.fields : {};

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  if (!isNew && contract.isPending) return null;
  if (!isNew && contract.error) return <ErrorText error={contract.error} />;

  const options = <T extends { id: string }>(items: T[] | undefined, label: (i: T) => string) =>
    (items ?? []).map((i) => ({ value: i.id, label: label(i) }));

  return (
    <>
      <Link
        to="/vertraege"
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"
      >
        <ArrowLeft className="h-4 w-4" strokeWidth={1.75} />
        Verträge
      </Link>
      <PageTitle
        description={
          contract.data
            ? [contract.data.provider_name, contract.data.contract_type_name, contract.data.holder_name]
                .filter(Boolean)
                .join(", ") || undefined
            : "Pflichtfeld ist nur die Bezeichnung. Mit Beginn und Kündigungsfrist berechnet Kontor den Kündigungstag."
        }
        action={
          contract.data && (
            <TrafficLight
              light={contract.data.deadline.traffic_light}
              withLabel
              label={contract.data.deadline.not_cancellable ? "nicht kündbar" : undefined}
            />
          )
        }
      >
        {isNew ? "Neuer Vertrag" : form.title || "Vertrag"}
      </PageTitle>
      {contract.data && <Summary contract={contract.data} />}
      {contract.data && <DecisionBox contract={contract.data} session={session} />}
      {contract.data && (
        <div className="mb-5 flex gap-1 overflow-x-auto border-b border-line" role="tablist">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`-mb-px shrink-0 border-b-2 px-3.5 py-2.5 text-[15px] transition-colors ${
                tab === t.id
                  ? "border-accent font-medium text-ink"
                  : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {t.label}
              {t.id === "prices" && contract.data!.prices.length > 0 && (
                <span className="ml-1.5 text-xs text-muted">{contract.data!.prices.length}</span>
              )}
            </button>
          ))}
        </div>
      )}
      {contract.data && tab === "prices" && <PricesTab contract={contract.data} />}
      {contract.data && tab === "deadlines" && <DeadlinesTab contract={contract.data} />}
      {contract.data && tab === "history" && <HistoryTab contract={contract.data} />}
      {contract.data && tab === "documents" && <DocumentsTab contract={contract.data} />}


      {(isNew || tab === "details") && (
      <form onSubmit={submit} className="space-y-4">
        <ErrorText error={save.error} />
        <fieldset disabled={readOnly} className="grid items-start gap-4 2xl:grid-cols-2">
          <Card title="Stammdaten">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextInput
                label="Bezeichnung"
                required
                value={form.title}
                onChange={(v) => set("title", v)}
                error={fieldErrors.title}
              />
              <div>
                <Select
                  label="Vertragsart"
                  value={form.contract_type_id}
                  onChange={chooseType}
                  empty="– auswählen –"
                  options={options(types.data, (t) => t.name)}
                />
                <NewContractTypeInline
                  isAdmin={session.user.role === "admin"}
                  onCreated={(t) => set("contract_type_id", t.id)}
                />
              </div>
              <Select
                label="Anbieter"
                value={form.provider_id}
                onChange={(v) => set("provider_id", v)}
                empty="– auswählen –"
                options={options(providers.data, (p) => p.name)}
                hint="Neue Anbieter unter „Stammdaten“ anlegen"
              />
              <Select
                label="Vertragsnehmer"
                value={form.holder_person_id}
                onChange={(v) => set("holder_person_id", v)}
                empty="– auswählen –"
                options={options(persons.data, (p) => p.name)}
              />
              <TextInput
                label="Vertragsnummer"
                value={form.contract_number}
                onChange={(v) => set("contract_number", toText(v))}
              />
              <TextInput
                label="Kundennummer"
                value={form.customer_number}
                onChange={(v) => set("customer_number", toText(v))}
              />
              <Select
                label="Status"
                value={form.status}
                onChange={(v) => set("status", (v ?? "active") as ContractInput["status"])}
                options={Object.entries(STATUS_LABELS).map(([value, label]) => ({ value, label }))}
              />
              <Select
                label="Objekt"
                value={form.object_ids[0] ?? null}
                onChange={(v) => set("object_ids", v ? [v] : [])}
                empty="– keins –"
                options={options(objects.data, (o) => o.label)}
              />
            </div>
          </Card>

          <Card
            title="Laufzeit und Kündigung"
            description="Daraus berechnet Kontor den letzten Kündigungstag."
          >
            {Object.values(contract.data?.field_sources ?? {}).includes("type_default") && (
              <p className="mb-5 flex items-start gap-2 rounded-[var(--radius-control)] bg-accent-soft px-3.5 py-2.5 text-sm text-accent-ink">
                <Info className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
                Laufzeit und Frist sind Vorschläge der Vertragsart. Bitte mit den Vertragsunterlagen
                abgleichen und den Vertragsbeginn eintragen.
              </p>
            )}
            <div className="grid gap-4 sm:grid-cols-3">
              <TextInput
                label="Beginn"
                type="date"
                value={form.start_date}
                onChange={(v) => set("start_date", toText(v))}
              />
              <TextInput
                label="Mindestlaufzeit (Monate)"
                type="number"
                value={form.min_term_months}
                onChange={(v) => set("min_term_months", toNumber(v) ?? 0)}
              />
              <Select
                label="Verlängerung"
                value={form.renewal_months === null ? "" : String(form.renewal_months)}
                onChange={(v) => set("renewal_months", v ? Number(v) : null)}
                empty="unbefristet (danach kündbar)"
                options={[1, 3, 6, 12, 24].map((m) => ({
                  value: String(m),
                  label: `um ${m} ${m === 1 ? "Monat" : "Monate"}`,
                }))}
              />
              <TextInput
                label="Kündigungsfrist"
                type="number"
                value={form.notice_amount}
                onChange={(v) => {
                  set("notice_amount", toNumber(v));
                  if (v && !form.notice_unit) set("notice_unit", "months");
                }}
              />
              <Select
                label="Einheit"
                value={form.notice_unit}
                onChange={(v) => set("notice_unit", v as ContractInput["notice_unit"])}
                empty="–"
                options={NOTICE_UNITS}
              />
              <Select
                label="Fristart"
                value={form.notice_basis}
                onChange={(v) => set("notice_basis", (v ?? "term_end") as ContractInput["notice_basis"])}
                options={NOTICE_BASES}
              />
              <TextInput
                label="Vertragsdatum (Abschluss)"
                type="date"
                value={form.contract_date}
                onChange={(v) => set("contract_date", toText(v))}
              />
              <TextInput
                label="Gekündigt zum"
                type="date"
                value={form.cancelled_to}
                onChange={(v) => set("cancelled_to", toText(v))}
              />
            </div>
          </Card>

          {selectedType && selectedType.field_definitions.length > 0 && (
            <Card title={`Angaben ${selectedType.name}`}>
              <div className="grid gap-4 sm:grid-cols-2">
                {selectedType.field_definitions.map((def) => (
                  <CustomField
                    key={def.key}
                    def={def}
                    value={form.custom_fields[def.key]}
                    error={fieldErrors[def.key]}
                    onChange={(v) => set("custom_fields", { ...form.custom_fields, [def.key]: v })}
                  />
                ))}
              </div>
            </Card>
          )}

          <Card title="Zahlung und Notizen">
            <div className="grid gap-4 sm:grid-cols-3">
              <Select
                label="Zahlungsweise"
                value={form.payment_frequency_months ? String(form.payment_frequency_months) : null}
                onChange={(v) => set("payment_frequency_months", v ? Number(v) : null)}
                empty="–"
                options={FREQUENCIES}
              />
              <TextInput
                label="Fällig am"
                type="date"
                value={form.payment_due_date}
                onChange={(v) => set("payment_due_date", toText(v))}
                hint="Ein Zahlungstermin, z. B. die letzte oder nächste Abbuchung"
              />
              <TextInput
                label="Zahlungsweg"
                value={form.payment_method}
                onChange={(v) => set("payment_method", toText(v))}
                hint="z. B. Lastschrift"
              />
              <TextInput
                label="Mandatsreferenz"
                value={form.mandate_reference}
                onChange={(v) => set("mandate_reference", toText(v))}
              />
            </div>
            <div className="mt-4 space-y-4">
              <TextArea label="Notizen" value={form.notes} onChange={(v) => set("notes", toText(v))} />
              <Checkbox
                label="Privat (nur Verwalter und beteiligte Personen sehen den Vertrag)"
                checked={form.is_private}
                onChange={(v) => set("is_private", v)}
              />
            </div>
          </Card>

          <Card title="Steuer" description="Für die Steuer-Übersicht: in welche Kategorie der Vertrag gehört und welcher Anteil zählt.">
            <div className="grid gap-4 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <Select
                label="Steuerkategorie"
                value={form.tax_category}
                onChange={(v) => set("tax_category", v as TaxCategory | null)}
                empty="nicht steuerrelevant"
                options={Object.entries(TAX_CATEGORIES).map(([value, c]) => ({ value, label: c.label }))}
                hint={form.tax_category ? TAX_CATEGORIES[form.tax_category].hint : undefined}
              />
              <TextInput
                label="Anteil in %"
                type="number"
                value={form.tax_share_percent}
                onChange={(v) => set("tax_share_percent", v === "" ? 100 : Math.min(100, Math.max(0, Number(v))))}
                disabled={!form.tax_category}
                hint="z. B. beruflicher Anteil, Lohnanteil"
              />
            </div>
          </Card>
        </fieldset>

        {!readOnly && (
          <div className="sticky bottom-20 z-10 flex flex-wrap items-center gap-3 rounded-[var(--radius-panel)] border border-line bg-surface/95 px-4 py-3 shadow-[0_8px_24px_-12px_rgba(22,35,43,0.25)] backdrop-blur md:bottom-4">
            <Button type="submit" className="px-6" disabled={save.isPending}>
              {save.isPending ? "Speichert …" : isNew ? "Vertrag anlegen" : "Änderungen speichern"}
            </Button>
            {save.isSuccess && <span className="text-sm text-ok">Gespeichert</span>}
            {!isNew && session.user.role === "admin" && (
              <Button
                type="button"
                variant="danger"
                className="ml-auto"
                onClick={() => {
                  if (confirm("Vertrag endgültig löschen?")) remove.mutate();
                }}
              >
                Vertrag löschen
              </Button>
            )}
          </div>
        )}
      </form>
      )}


    </>
  );
}

function CustomField({
  def,
  value,
  error,
  onChange,
}: {
  def: FieldDefinition;
  value: unknown;
  error?: string;
  onChange: (value: unknown) => void;
}) {
  const label = def.unit ? `${def.label} (${def.unit})` : def.label;
  if (def.type === "bool") {
    return <Checkbox label={def.label} checked={value === true} onChange={onChange} />;
  }
  if (def.type === "select") {
    return (
      <Select
        label={label}
        value={(value as string) ?? null}
        onChange={onChange}
        empty="–"
        options={(def.options ?? []).map((o) => ({ value: o, label: o }))}
        error={error}
      />
    );
  }
  const type = def.type === "date" ? "date" : def.type === "text" ? "text" : "number";
  return (
    <TextInput
      label={label}
      type={type}
      value={value as string | number | null}
      onChange={(v) => onChange(v === "" ? null : v)}
      error={error}
    />
  );
}

function Summary({ contract }: { contract: Contract }) {
  const d = contract.deadline;
  const rare = (contract.payment_frequency_months ?? 1) > 1;
  const next = d.cancelled
    ? "Kündigungsbestätigung prüfen und in Paperless ablegen."
    : d.not_cancellable
      ? "Nichts zu entscheiden. Die Zahlungen stehen in der Liquiditätsvorschau unter Kosten."
      : d.last_cancellation_day && contract.cost_of_inaction
        ? `Entscheiden, ob der Vertrag bleibt. Ohne Kündigung ${
            d.prepaid ? "ist die nächste Zahlung" : "kostet die nächste Verlängerung"
          } ${formatMoney(contract.cost_of_inaction)}.`
        : d.last_cancellation_day
          ? "Preis erfassen, dann zeigt Kontor die Kosten einer Verlängerung."
          : rare
            ? "Vertragsbeginn oder „Fällig am“ und Kündigungsfrist eintragen."
            : "Vertragsbeginn und Kündigungsfrist eintragen."
  return (
    <div className="mb-6 space-y-3">
      <section className="grid divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface md:grid-cols-[1fr_1.4fr_1.4fr] md:divide-x md:divide-y-0">
        <div className="p-5">
          <p className="text-[13px] text-muted">Kosten pro Monat</p>
          <p className="tabular mt-1 text-[26px] font-semibold tracking-tight">
            {formatMoney(contract.monthly_cost)}
          </p>
          {contract.next_payment_due && contract.next_payment_amount && (
            <p className="mt-1 text-sm text-muted">
              Nächste Zahlung {formatMoney(contract.next_payment_amount)} am {formatDate(contract.next_payment_due)}
            </p>
          )}
        </div>
        <div className="p-5">
          <p className="text-[13px] text-muted">Kündigen bis</p>
          <p className="mt-1 text-[22px] font-semibold tracking-tight">
            {d.cancelled
              ? `gekündigt zum ${formatDate(d.term_end)}`
              : d.not_cancellable
                ? "nicht kündbar"
                : d.last_cancellation_day
                ? formatDate(d.last_cancellation_day)
                : "noch unbekannt"}
            {d.last_cancellation_day && !d.cancelled && (
              <span className="ml-2 text-[15px] font-normal text-muted">
                {daysPhrase(d.days_left)}
              </span>
            )}
          </p>
          <p className="mt-1 text-sm text-muted">
            {d.term_end && !d.cancelled && `Laufzeit endet ${formatDate(d.term_end)}. `}
            {d.rule}
          </p>
        </div>
        <div className="p-5">
          <p className="text-[13px] text-muted">Nächster Schritt</p>
          <p className="mt-1 text-[15px]">{next}</p>
        </div>
      </section>
      {contract.optimizations.length > 0 && <OptimizationHints contract={contract} />}
      {contract.hints.map((h) => (
        <p
          key={h}
          className="flex items-start gap-2 rounded-[var(--radius-control)] bg-soon-soft px-4 py-3 text-sm text-[#7a5206]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
          {h}
        </p>
      ))}
    </div>
  );
}

function OptimizationHints({ contract }: { contract: Contract }) {
  const client = useQueryClient();
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["contracts"] });
    client.invalidateQueries({ queryKey: ["optimizations"] });
  };
  const dismiss = useMutation({
    mutationFn: (kind: string) => post(`/contracts/${contract.id}/hints/${kind}/dismiss`, {}),
    onSuccess: refresh,
  });
  const keep = useMutation({
    mutationFn: () =>
      post(`/contracts/${contract.id}/decisions`, {
        decision: "keep",
        decided_on: new Date().toISOString().slice(0, 10),
        note: "Nutzung bestätigt",
      }),
    onSuccess: () => {
      refresh();
      client.invalidateQueries({ queryKey: ["decisions", contract.id] });
    },
  });
  return (
    <>
      {contract.optimizations.map((o) => (
        <div key={o.kind} className="flex items-start gap-2 rounded-[var(--radius-control)] bg-accent-soft px-4 py-3 text-sm text-accent-ink">
          <PiggyBank className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
          <div className="min-w-0 flex-1">
            <p>
              <span className="font-medium">{o.message}</span> {o.detail}
              {o.saving && <span className="font-medium"> Möglich: etwa {formatMoney(o.saving)} im Jahr.</span>}
            </p>
            {o.related.length > 0 && (
              <p className="mt-1">
                {o.related.map((r, i) => (
                  <span key={r.id}>
                    {i > 0 && ", "}
                    <Link to={`/vertraege/${r.id}`} className="underline underline-offset-2">
                      {r.title}
                    </Link>
                  </span>
                ))}
              </p>
            )}
            {contract.can_edit && (
              <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                {o.kind === "usage_review" && (
                  <button onClick={() => keep.mutate()} disabled={keep.isPending} className="font-medium underline underline-offset-2">
                    Ja, behalten
                  </button>
                )}
                <button onClick={() => dismiss.mutate(o.kind)} disabled={dismiss.isPending} className="underline underline-offset-2">
                  Ausblenden
                </button>
              </p>
            )}
          </div>
        </div>
      ))}
      <ErrorText error={dismiss.error ?? keep.error} />
    </>
  );
}
