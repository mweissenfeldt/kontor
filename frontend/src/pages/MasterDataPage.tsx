import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { del, post, put, type Session } from "../api";
import { Select, TextInput, toText } from "../components/form";
import { Card, PageTitle } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { useObjects, usePersons, useProviders } from "../queries";
import { MEDIUM_LABELS, OBJECT_KIND_LABELS } from "../types";
import { AreasPanel } from "./AreasPanel";
import { CheckRulesPanel } from "./CheckRulesPanel";
import { ClaudePanel } from "./ClaudePanel";
import { EmergencyPanel } from "./EmergencyPanel";
import { ContractTypesPanel } from "./ContractTypesPanel";

type Tab = "persons" | "providers" | "objects" | "types" | "areas" | "rules" | "emergency" | "claude";

const TABS: { id: Tab; label: string }[] = [
  { id: "persons", label: "Personen" },
  { id: "providers", label: "Anbieter" },
  { id: "objects", label: "Objekte" },
  { id: "types", label: "Vertragsarten" },
  { id: "areas", label: "Bereiche" },
  { id: "rules", label: "Prüfregeln" },
  { id: "emergency", label: "Notfall" },
  { id: "claude", label: "Claude" },
];

type ItemTab = Exclude<Tab, "types" | "areas" | "rules" | "emergency" | "claude">;

interface FieldSpec {
  key: string;
  label: string;
  type?: "text" | "date" | "email" | "url";
  options?: { value: string; label: string }[];
  required?: boolean;
}

const FIELDS: Record<ItemTab, FieldSpec[]> = {
  persons: [
    { key: "name", label: "Name", required: true },
    { key: "relationship_label", label: "Beziehung" },
    { key: "birth_date", label: "Geburtsdatum", type: "date" },
  ],
  providers: [
    { key: "name", label: "Name", required: true },
    { key: "email", label: "E-Mail", type: "email" },
    { key: "phone", label: "Telefon" },
    { key: "portal_url", label: "Kundenportal", type: "url" },
    { key: "address", label: "Anschrift" },
    { key: "cancellation_address", label: "Kündigungsadresse" },
    { key: "iban", label: "IBAN" },
    { key: "creditor_id", label: "Gläubiger-ID" },
  ],
  objects: [
    {
      key: "kind",
      label: "Typ",
      required: true,
      options: Object.entries(OBJECT_KIND_LABELS).map(([value, label]) => ({ value, label })),
    },
    { key: "label", label: "Bezeichnung", required: true },
    { key: "identifier", label: "Kennung (Kennzeichen, Zählernummer)" },
    {
      key: "medium",
      label: "Sparte (nur bei Zählern)",
      options: Object.entries(MEDIUM_LABELS).map(([value, label]) => ({ value, label })),
    },
  ],
};

type Item = { id: string } & Record<string, string | null>;

export function MasterDataPage({ session }: { session: Session }) {
  const [params, setParams] = useSearchParams();
  const tab = (TABS.some((t) => t.id === params.get("reiter")) ? params.get("reiter") : "persons") as Tab;
  const setTab = (id: Tab) => setParams(id === "persons" ? {} : { reiter: id }, { replace: true });
  const queries = { persons: usePersons(), providers: useProviders(), objects: useObjects() };
  const items = (
    tab === "types" || tab === "areas" || tab === "rules" || tab === "emergency" || tab === "claude" ? [] : (queries[tab].data ?? [])
  ) as unknown as Item[];
  const canWrite = session.user.role !== "restricted";

  return (
    <>
      <PageTitle description="Wer Verträge hat, mit wem sie bestehen, worauf sie sich beziehen und welche Vertragsarten es gibt, welche Prüfregeln gelten und was im Notfall wichtig ist.">
        Stammdaten
      </PageTitle>
      <div className="mb-4 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`rounded-full px-3.5 py-1.5 text-sm transition-colors ${
              tab === t.id
                ? "bg-ink text-white"
                : "border border-line bg-surface text-muted hover:text-ink"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div className={`grid grid-cols-1 gap-4 ${tab === "types" ? "lg:grid-cols-[20rem_minmax(0,1fr)]" : "lg:grid-cols-[minmax(0,1fr)_22rem]"}`}>
        {tab === "types" ? (
          <ContractTypesPanel isAdmin={session.user.role === "admin"} />
        ) : tab === "areas" ? (
          <AreasPanel isAdmin={session.user.role === "admin"} />
        ) : tab === "rules" ? (
          <CheckRulesPanel isAdmin={session.user.role === "admin"} />
        ) : tab === "claude" ? (
          <ClaudePanel isAdmin={session.user.role === "admin"} />
        ) : tab === "emergency" ? (
          <div className="space-y-4 lg:col-span-2">
            <EmergencyPanel isAdmin={session.user.role === "admin"} />
          </div>
        ) : (
          <ItemList
            key={tab}
            tab={tab}
            items={items}
            isAdmin={session.user.role === "admin"}
            canWrite={canWrite}
          />
        )}
      </div>
    </>
  );
}

function ItemList({
  tab,
  items,
  isAdmin,
  canWrite,
}: {
  tab: ItemTab;
  items: Item[];
  isAdmin: boolean;
  canWrite: boolean;
}) {
  const client = useQueryClient();
  const [editing, setEditing] = useState<Item | null>(null);
  const remove = useMutation({
    mutationFn: (id: string) => del(`/${tab}/${id}`),
    onSuccess: () => client.invalidateQueries({ queryKey: [tab] }),
  });
  const describe = (item: Item) =>
    tab === "objects"
      ? [OBJECT_KIND_LABELS[item.kind as keyof typeof OBJECT_KIND_LABELS], item.identifier]
      : tab === "providers"
        ? [item.email, item.phone]
        : [item.relationship_label];

  return (
    <>
      <Card>
        {items.length === 0 ? (
          <p className="text-sm text-muted">Noch keine Einträge.</p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((item) => (
              <li key={item.id} className="flex items-center gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{item.name ?? item.label}</p>
                  <p className="truncate text-xs text-muted">
                    {describe(item).filter(Boolean).join(" · ")}
                  </p>
                </div>
                {canWrite && (
                  <button className="text-xs underline" onClick={() => setEditing(item)}>
                    bearbeiten
                  </button>
                )}
                {isAdmin && (
                  <button
                    className="text-xs text-urgent underline"
                    onClick={() => {
                      if (confirm("Eintrag löschen?")) remove.mutate(item.id);
                    }}
                  >
                    löschen
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
        <ErrorText error={remove.error} />
      </Card>
      {canWrite && (
        <ItemForm
          key={editing?.id ?? "new"}
          tab={tab}
          item={editing}
          onDone={() => setEditing(null)}
        />
      )}
    </>
  );
}

function ItemForm({ tab, item, onDone }: { tab: ItemTab; item: Item | null; onDone: () => void }) {
  const client = useQueryClient();
  const fields = FIELDS[tab];
  const initial = Object.fromEntries(fields.map((f) => [f.key, item?.[f.key] ?? null]));
  if (tab === "objects" && !initial.kind) initial.kind = "vehicle";
  const [values, setValues] = useState<Record<string, string | null>>(initial);

  const save = useMutation({
    mutationFn: () => {
      // Keep fields that this form does not show (e.g. a person's linked login).
      const body = { ...(item ?? {}), ...values };
      return item ? put(`/${tab}/${item.id}`, body) : post(`/${tab}`, body);
    },
    onSuccess: () => {
      client.invalidateQueries({ queryKey: [tab] });
      setValues(Object.fromEntries(fields.map((f) => [f.key, null])));
      onDone();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <Card title={item ? "Bearbeiten" : "Neu anlegen"}>
      <form onSubmit={submit} className="space-y-3">
        <ErrorText error={save.error} />
        {fields.filter((f) => f.key !== "medium" || values.kind === "meter").map((f) =>
          f.options ? (
            <Select
              key={f.key}
              label={f.label}
              value={values[f.key]}
              onChange={(v) => setValues({ ...values, [f.key]: v })}
              options={f.options}
              empty={f.required ? undefined : "–"}
            />
          ) : (
            <TextInput
              key={f.key}
              label={f.label}
              type={f.type}
              required={f.required}
              value={values[f.key]}
              onChange={(v) => setValues({ ...values, [f.key]: toText(v) })}
            />
          ),
        )}
        <div className="flex items-center gap-3">
          <Button type="submit" block disabled={save.isPending}>
            Speichern
          </Button>
          {item && (
            <Button type="button" variant="link" onClick={onDone}>
              Abbrechen
            </Button>
          )}
        </div>
      </form>
    </Card>
  );
}
