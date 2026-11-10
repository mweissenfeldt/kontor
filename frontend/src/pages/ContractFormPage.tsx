import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { AlertTriangle, ArrowLeft, Info } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { ApiError, del, post, put, type Session } from "../api";
import { Checkbox, Select, TextArea, TextInput, toNumber, toText } from "../components/form";
import { Card, PageTitle } from "../components/Layout";
import { daysPhrase, TrafficLight } from "../components/TrafficLight";
import { Button, ErrorText } from "../components/ui";
import { useContract, useContractTypes, useObjects, usePersons, useProviders } from "../queries";
import {
  type Contract,
  type ContractInput,
  emptyContract,
  type FieldDefinition,
  formatDate,
  formatMoney,
  PRICE_KIND_LABELS,
  type PriceKind,
  STATUS_LABELS,
} from "../types";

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
];
const FREQUENCIES = [
  { value: "1", label: "monatlich" },
  { value: "3", label: "vierteljährlich" },
  { value: "6", label: "halbjährlich" },
  { value: "12", label: "jährlich" },
];

const INTERVALS = [
  { value: "1", label: "Monat" },
  { value: "3", label: "Quartal" },
  { value: "6", label: "Halbjahr" },
  { value: "12", label: "Jahr" },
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
        action={contract.data && <TrafficLight light={contract.data.deadline.traffic_light} withLabel />}
      >
        {isNew ? "Neuer Vertrag" : form.title || "Vertrag"}
      </PageTitle>
      {contract.data && <Summary contract={contract.data} />}

      <form onSubmit={submit} className="space-y-4">
        <ErrorText error={save.error} />
        <fieldset disabled={readOnly} className="space-y-4">
          <Card title="Stammdaten">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextInput
                label="Bezeichnung"
                required
                value={form.title}
                onChange={(v) => set("title", v)}
                error={fieldErrors.title}
              />
              <Select
                label="Vertragsart"
                value={form.contract_type_id}
                onChange={chooseType}
                empty="– auswählen –"
                options={options(types.data, (t) => t.name)}
              />
              <Select
                label="Anbieter"
                value={form.provider_id}
                onChange={(v) => set("provider_id", v)}
                empty="– auswählen –"
                options={options(providers.data, (p) => p.name)}
                hint="Neue Anbieter unter „Personen & Anbieter“ anlegen"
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

      {contract.data && <Prices contract={contract.data} />}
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
  const next = d.cancelled
    ? "Kündigungsbestätigung prüfen und in Paperless ablegen."
    : d.last_cancellation_day && contract.cost_of_inaction
      ? `Entscheiden, ob der Vertrag bleibt. Ohne Kündigung kostet die nächste Verlängerung ${formatMoney(contract.cost_of_inaction)}.`
      : d.last_cancellation_day
        ? "Preis erfassen, dann zeigt Kontor die Kosten einer Verlängerung."
        : "Vertragsbeginn und Kündigungsfrist eintragen.";
  return (
    <div className="mb-6 space-y-3">
      <section className="grid divide-y divide-line rounded-[var(--radius-panel)] border border-line bg-surface md:grid-cols-[1fr_1.4fr_1.4fr] md:divide-x md:divide-y-0">
        <div className="p-5">
          <p className="text-[13px] text-muted">Kosten pro Monat</p>
          <p className="tabular mt-1 text-[26px] font-semibold tracking-tight">
            {formatMoney(contract.monthly_cost)}
          </p>
        </div>
        <div className="p-5">
          <p className="text-[13px] text-muted">Kündigen bis</p>
          <p className="mt-1 text-[22px] font-semibold tracking-tight">
            {d.cancelled
              ? `gekündigt zum ${formatDate(d.term_end)}`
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

function Prices({ contract }: { contract: Contract }) {
  const client = useQueryClient();
  const [price, setPrice] = useState({
    valid_from: new Date().toISOString().slice(0, 10),
    amount: "",
    interval_months: 1,
    kind: "premium" as PriceKind,
  });
  const onSaved = (saved: Contract) => {
    client.setQueryData(["contracts", saved.id], saved);
    client.invalidateQueries({ queryKey: ["contracts"], exact: true });
  };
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

  return (
    <div className="mt-4">
      <Card title="Preisverlauf">
        {contract.prices.length > 0 && (
          <table className="mb-4 w-full text-sm">
            <tbody>
              {contract.prices.map((p) => (
                <tr key={p.id} className="border-b border-line last:border-0">
                  <td className="py-2">ab {formatDate(p.valid_from)}</td>
                  <td className="py-2">{PRICE_KIND_LABELS[p.kind]}</td>
                  <td className="py-2 text-right tabular-nums">
                    {formatMoney(p.amount)} / {p.interval_months === 1 ? "Monat" : `${p.interval_months} Monate`}
                  </td>
                  {contract.can_edit && (
                    <td className="py-2 text-right">
                      <button
                        className="text-xs text-muted underline"
                        onClick={() => remove.mutate(p.id)}
                      >
                        entfernen
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {contract.can_edit && (
          <form
            className="grid items-end gap-3 sm:grid-cols-5"
            onSubmit={(e) => {
              e.preventDefault();
              add.mutate();
            }}
          >
            <TextInput
              label="gültig ab"
              type="date"
              value={price.valid_from}
              onChange={(v) => setPrice({ ...price, valid_from: v })}
            />
            <TextInput
              label="Betrag (€)"
              type="number"
              required
              value={price.amount}
              onChange={(v) => setPrice({ ...price, amount: v })}
            />
            <Select
              label="je"
              value={String(price.interval_months)}
              onChange={(v) => setPrice({ ...price, interval_months: Number(v ?? 1) })}
              options={INTERVALS}
            />
            <Select
              label="Art"
              value={price.kind}
              onChange={(v) => setPrice({ ...price, kind: (v ?? "premium") as PriceKind })}
              options={Object.entries(PRICE_KIND_LABELS).map(([value, label]) => ({ value, label }))}
            />
            <Button type="submit" variant="secondary" disabled={add.isPending}>
              Preis hinzufügen
            </Button>
          </form>
        )}
        <ErrorText error={add.error} />
      </Card>
    </div>
  );
}
