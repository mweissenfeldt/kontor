import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";

import { del, post, put } from "../api";
import { Select, TextInput, toNumber } from "../components/form";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { useAreaLabel, useAreas, useContractTypes } from "../queries";
import { type Area, type ContractType, type FieldDefinition } from "../types";

const FIELD_TYPES: { value: FieldDefinition["type"]; label: string }[] = [
  { value: "text", label: "Text" },
  { value: "number", label: "Zahl" },
  { value: "money", label: "Betrag (€)" },
  { value: "date", label: "Datum" },
  { value: "bool", label: "Ja/Nein" },
  { value: "select", label: "Auswahl" },
];
const TYPE_LABEL = Object.fromEntries(FIELD_TYPES.map((t) => [t.value, t.label]));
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

function useAreaOptions() {
  const { data } = useAreas();
  return (data ?? []).map((a) => ({ value: a.key, label: a.name }));
}

interface Terms {
  min_term_months?: number | null;
  renewal_months?: number | null;
  notice_amount?: number | null;
  notice_unit?: string | null;
  notice_basis?: string | null;
}

interface Draft {
  name: string;
  area: Area;
  terms: Terms;
  fields: (FieldDefinition & { isNew?: boolean; optionsText?: string })[];
  benchmarkMonthly: string;
  benchmarkCent: string; // ct/kWh as typed, stored as €/kWh
}

type TypeWithCount = ContractType & { contract_count: number };

/** Turn a label into a stable field key: "Selbstbeteiligung (€)" → "selbstbeteiligung". */
function keyFrom(label: string, taken: string[]): string {
  const base =
    label
      .toLowerCase()
      .replace(/ä/g, "ae")
      .replace(/ö/g, "oe")
      .replace(/ü/g, "ue")
      .replace(/ß/g, "ss")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .slice(0, 40) || "feld";
  let key = base;
  for (let i = 2; taken.includes(key); i++) key = `${base}_${i}`;
  return key;
}

function toDraft(t: ContractType | null): Draft {
  return {
    name: t?.name ?? "",
    area: t?.area ?? "",
    terms: { ...((t?.default_terms ?? {}) as Terms) },
    fields: (t?.field_definitions ?? []).map((f) => ({ ...f, optionsText: (f.options ?? []).join(", ") })),
    benchmarkMonthly: t?.benchmark_monthly ? String(Number(t.benchmark_monthly)).replace(".", ",") : "",
    benchmarkCent: t?.benchmark_unit_price ? String(Number(t.benchmark_unit_price) * 100).replace(".", ",") : "",
  };
}

export function ContractTypesPanel({ isAdmin }: { isAdmin: boolean }) {
  const types = useContractTypes();
  const areaLabel = useAreaLabel();
  const list = (types.data ?? []) as TypeWithCount[];
  const [selected, setSelected] = useState<string | "new" | null>(null);
  const current = list.find((t) => t.id === selected) ?? null;

  return (
    <>
      <Card>
        {list.length === 0 ? (
          <p className="text-sm text-muted">Noch keine Vertragsarten.</p>
        ) : (
          <ul className="divide-y divide-line">
            {list.map((t) => (
              <li key={t.id}>
                <button
                  onClick={() => setSelected(t.id)}
                  className={`flex w-full items-center gap-3 rounded-[var(--radius-control)] px-2 py-2.5 text-left hover:bg-canvas ${
                    selected === t.id ? "bg-accent-soft" : ""
                  }`}
                >
                  <span className="min-w-0 flex-1">
                    <span className="block font-medium">{t.name}</span>
                    <span className="block truncate text-xs text-muted">
                      {areaLabel(t.area)} · {t.field_definitions.length}{" "}
                      {t.field_definitions.length === 1 ? "Zusatzfeld" : "Zusatzfelder"}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs text-muted">
                    {t.contract_count === 1 ? "1 Vertrag" : `${t.contract_count} Verträge`}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {isAdmin && (
          <button
            onClick={() => setSelected("new")}
            className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline"
          >
            <Plus className="h-4 w-4" /> Neue Vertragsart
          </button>
        )}
        <ErrorText error={types.error} />
      </Card>
      {selected === "new" || current ? (
        <TypeForm
          key={selected}
          type={selected === "new" ? null : current}
          readOnly={!isAdmin}
          onDone={(id) => setSelected(id)}
        />
      ) : (
        <Card>
          <p className="text-sm text-muted">
            Wähle eine Vertragsart, um Bereich, Standardfristen und Zusatzfelder zu sehen
            {isAdmin ? " oder zu ändern" : ""}. Neue Verträge übernehmen die Fristen als Vorschlag; die
            Zusatzfelder erscheinen im Vertrag und werden beim Auslesen von Dokumenten gesucht.
          </p>
        </Card>
      )}
    </>
  );
}

function TypeForm({
  type,
  readOnly,
  onDone,
}: {
  type: TypeWithCount | null;
  readOnly: boolean;
  onDone: (id: string | null) => void;
}) {
  const client = useQueryClient();
  const areaOptions = useAreaOptions();
  const [draft, setDraft] = useState<Draft>(() => toDraft(type));
  const setTerm = (key: keyof Terms, value: number | string | null) =>
    setDraft((d) => ({ ...d, terms: { ...d.terms, [key]: value } }));
  const setField = (i: number, patch: Partial<Draft["fields"][number]>) =>
    setDraft((d) => ({ ...d, fields: d.fields.map((f, j) => (j === i ? { ...f, ...patch } : f)) }));
  const move = (i: number, by: number) =>
    setDraft((d) => {
      const fields = [...d.fields];
      const [item] = fields.splice(i, 1);
      fields.splice(i + by, 0, item);
      return { ...d, fields };
    });

  const save = useMutation({
    mutationFn: () => {
      const taken: string[] = [];
      const fields = draft.fields
        .filter((f) => f.label.trim())
        .map((f) => {
          const key = f.isNew ? keyFrom(f.label, taken) : f.key;
          taken.push(key);
          const def: FieldDefinition = { key, label: f.label.trim(), type: f.type };
          if (f.unit?.trim()) def.unit = f.unit.trim();
          if (f.type === "select") {
            def.options = (f.optionsText ?? "")
              .split(",")
              .map((o) => o.trim())
              .filter(Boolean);
          }
          return def;
        });
      const decimal = (v: string) => (v.trim() ? Number(v.replace(",", ".")) : null);
      const cent = decimal(draft.benchmarkCent);
      const body = {
        name: draft.name.trim(),
        area: draft.area,
        field_definitions: fields,
        default_terms: draft.terms,
        benchmark_monthly: decimal(draft.benchmarkMonthly),
        benchmark_unit_price: cent === null ? null : Math.round(cent * 100) / 10000,
      };
      return type ? put<ContractType>(`/contract-types/${type.id}`, body) : post<ContractType>("/contract-types", body);
    },
    onSuccess: (saved) => {
      client.invalidateQueries({ queryKey: ["contract-types"] });
      onDone(saved.id);
    },
  });
  const remove = useMutation({
    mutationFn: () => del(`/contract-types/${type!.id}`),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["contract-types"] });
      onDone(null);
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  const used = (type?.contract_count ?? 0) > 0;

  return (
    <Card title={type ? type.name : "Neue Vertragsart"} description={used ? `Wird von ${type!.contract_count} Verträgen genutzt.` : undefined}>
      <form onSubmit={submit} className="space-y-6">
        <fieldset disabled={readOnly} className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <TextInput label="Name" value={draft.name} onChange={(v) => setDraft((d) => ({ ...d, name: v }))} required />
            <Select
              label="Bereich"
              value={draft.area}
              onChange={(v) => setDraft((d) => ({ ...d, area: (v ?? "") as Area }))}
              empty="– auswählen –"
              options={areaOptions}
            />
          </div>

          <section>
            <h3 className="text-sm font-semibold">Standardfristen</h3>
            <p className="mb-3 text-xs text-muted">Vorschlag für neue Verträge dieser Art; am Vertrag änderbar.</p>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              <TextInput
                label="Mindestlaufzeit (Monate)"
                type="number"
                value={draft.terms.min_term_months ?? ""}
                onChange={(v) => setTerm("min_term_months", toNumber(v))}
              />
              <TextInput
                label="Verlängerung (Monate)"
                type="number"
                hint="leer = unbefristet"
                value={draft.terms.renewal_months ?? ""}
                onChange={(v) => setTerm("renewal_months", toNumber(v))}
              />
              <Select
                label="Fristart"
                value={draft.terms.notice_basis ?? null}
                onChange={(v) => setTerm("notice_basis", v)}
                empty="–"
                options={NOTICE_BASES}
              />
              <TextInput
                label="Kündigungsfrist"
                type="number"
                value={draft.terms.notice_amount ?? ""}
                onChange={(v) => {
                  setTerm("notice_amount", toNumber(v));
                  if (v && !draft.terms.notice_unit) setTerm("notice_unit", "months");
                }}
              />
              <Select
                label="Einheit"
                value={draft.terms.notice_unit ?? null}
                onChange={(v) => setTerm("notice_unit", v)}
                empty="–"
                options={NOTICE_UNITS}
              />
            </div>
          </section>

          <section>
            <h3 className="text-sm font-semibold">Vergleichswert</h3>
            <p className="mb-3 text-xs text-muted">
              Was ein Vertrag dieser Art üblicherweise kostet. Teurere Verträge bekommen den Sparhinweis „Preis über Vergleichswert“. Leer lassen, wenn es
              keinen sinnvollen Wert gibt.
            </p>
            <div className="grid grid-cols-2 gap-4">
              <TextInput
                label="Kosten pro Monat (€)"
                value={draft.benchmarkMonthly}
                onChange={(v) => setDraft((d) => ({ ...d, benchmarkMonthly: v }))}
                placeholder="z. B. 15"
              />
              <TextInput
                label="Arbeitspreis (ct/kWh)"
                value={draft.benchmarkCent}
                onChange={(v) => setDraft((d) => ({ ...d, benchmarkCent: v }))}
                placeholder="nur Energie, z. B. 30"
              />
            </div>
          </section>

          <section>
            <h3 className="text-sm font-semibold">Zusatzfelder</h3>
            <p className="mb-3 text-xs text-muted">
              Felder, die nur diese Vertragsart hat (z. B. Versicherungssumme). Felder mit Werten in Verträgen lassen
              sich umbenennen, aber nicht entfernen oder im Typ ändern.
            </p>
            {draft.fields.length === 0 && <p className="mb-3 text-sm text-muted">Keine Zusatzfelder.</p>}
            <ul className="space-y-3">
              {draft.fields.map((f, i) => (
                <li key={f.isNew ? `new-${i}` : f.key} className="rounded-[var(--radius-control)] border border-line p-3">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
                    <TextInput label="Bezeichnung" value={f.label} onChange={(v) => setField(i, { label: v })} />
                    <Select
                      label="Typ"
                      value={f.type}
                      onChange={(v) => setField(i, { type: (v ?? "text") as FieldDefinition["type"] })}
                      options={FIELD_TYPES}
                    />
                    <TextInput label="Einheit" value={f.unit ?? ""} onChange={(v) => setField(i, { unit: v })} />
                  </div>
                  {f.type === "select" && (
                    <TextInput
                      className="mt-3"
                      label="Auswahlwerte"
                      hint="durch Komma getrennt"
                      value={f.optionsText ?? ""}
                      onChange={(v) => setField(i, { optionsText: v })}
                    />
                  )}
                  {!readOnly && (
                    <div className="mt-2 flex items-center gap-3 text-xs text-muted">
                      {!f.isNew && <span>Schlüssel {f.key} · {TYPE_LABEL[f.type]}</span>}
                      <span className="flex-1" />
                      <button type="button" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Nach oben" className="hover:text-ink disabled:opacity-30">
                        <ArrowUp className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        disabled={i === draft.fields.length - 1}
                        onClick={() => move(i, 1)}
                        aria-label="Nach unten"
                        className="hover:text-ink disabled:opacity-30"
                      >
                        <ArrowDown className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDraft((d) => ({ ...d, fields: d.fields.filter((_, j) => j !== i) }))}
                        className="inline-flex items-center gap-1 hover:text-urgent"
                      >
                        <Trash2 className="h-4 w-4" /> Entfernen
                      </button>
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {!readOnly && (
              <button
                type="button"
                onClick={() =>
                  setDraft((d) => ({ ...d, fields: [...d.fields, { key: "", label: "", type: "text", isNew: true }] }))
                }
                className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline"
              >
                <Plus className="h-4 w-4" /> Zusatzfeld hinzufügen
              </button>
            )}
          </section>
        </fieldset>

        {!readOnly && (
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={save.isPending || !draft.name.trim() || !draft.area}>
              {type ? "Änderungen speichern" : "Vertragsart anlegen"}
            </Button>
            {type && !used && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  if (confirm(`Vertragsart „${type.name}“ löschen?`)) remove.mutate();
                }}
              >
                Löschen
              </Button>
            )}
            {type && used && <span className="text-xs text-muted">Löschen geht erst, wenn kein Vertrag sie mehr nutzt.</span>}
          </div>
        )}
        <ErrorText error={save.error ?? remove.error} />
      </form>
    </Card>
  );
}

/**
 * Inline "+ Neue Vertragsart" below a type select (contract form, intake).
 * Creates the type with name and area only; fields and terms follow in Stammdaten.
 */
export function NewContractTypeInline({
  isAdmin,
  onCreated,
  suggestion = "",
}: {
  isAdmin: boolean;
  onCreated: (type: ContractType) => void;
  suggestion?: string;
}) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(suggestion);
  const areaOptions = useAreaOptions();
  const [area, setArea] = useState<Area>("");
  const create = useMutation({
    mutationFn: () =>
      post<ContractType>("/contract-types", {
        name: name.trim(),
        area: area || areaOptions[0]?.value,
        field_definitions: [],
        default_terms: {},
      }),
    onSuccess: async (created) => {
      await client.invalidateQueries({ queryKey: ["contract-types"] });
      onCreated(created);
      setOpen(false);
      setName("");
    },
  });

  if (!isAdmin) {
    return <p className="mt-1 text-xs text-muted">Fehlt eine Vertragsart? Verwalter legen sie unter „Stammdaten“ an.</p>;
  }
  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-accent-ink hover:underline"
      >
        <Plus className="h-3.5 w-3.5" /> Neue Vertragsart
      </button>
    );
  }
  return (
    <div
      className="mt-2 space-y-3 rounded-[var(--radius-control)] border border-line bg-canvas p-3"
      onKeyDown={(e) => {
        // Sits inside the contract form: Enter must create the type, not submit the contract.
        if (e.key === "Enter") {
          e.preventDefault();
          if (name.trim() && !create.isPending) create.mutate();
        }
      }}
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <TextInput label="Name der Vertragsart" value={name} onChange={setName} />
        <Select
          label="Bereich"
          value={area || areaOptions[0]?.value || ""}
          onChange={(v) => setArea((v ?? "") as Area)}
          options={areaOptions}
        />
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" disabled={!name.trim() || create.isPending} onClick={() => create.mutate()}>
          Anlegen und auswählen
        </Button>
        <button type="button" onClick={() => setOpen(false)} className="text-sm text-muted hover:text-ink">
          Abbrechen
        </button>
      </div>
      <p className="text-xs text-muted">Zusatzfelder und Standardfristen ergänzt du danach unter „Stammdaten → Vertragsarten“.</p>
      <ErrorText error={create.error} />
    </div>
  );
}
