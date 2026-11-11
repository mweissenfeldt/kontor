import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Pencil, RotateCcw } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { post, put } from "../api";
import { TextArea, TextInput } from "../components/form";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { useAreas, useCheckRules, useContractTypes } from "../queries";
import type { CheckRule } from "../types";

const CONSUMER_AUTO_RENEWAL = "consumer_auto_renewal";
const SAVING_KINDS = ["double_insurance", "usage_review", "price_increase", "price_above_benchmark"];

/** Check rules (Prüfregeln): hints shown on contracts; wording and parameters are adjustable. */
export function CheckRulesPanel({ isAdmin }: { isAdmin: boolean }) {
  const rules = useCheckRules();
  return (
    <>
      <div className="space-y-4">
        {(rules.data ?? []).map((rule) => (
          <RuleCard key={rule.id} rule={rule} isAdmin={isAdmin} />
        ))}
        {rules.isSuccess && rules.data.length === 0 && (
          <Card>
            <p className="text-sm text-muted">Noch keine Prüfregeln vorhanden.</p>
          </Card>
        )}
        <ErrorText error={rules.error} />
      </div>
      <Card title="Prüfregeln" description="Hinweise am Vertrag, wenn Laufzeit oder Frist auffällig sind.">
        <div className="space-y-3 text-sm text-muted">
          <p>
            Trifft eine aktive Regel zu, steht ihr Hinweis auf der Vertragsseite: gelb für rechtliche Auffälligkeiten, grünblau für Sparhinweise, die
            zusätzlich auf der Übersicht unter „Sparpotenzial“ stehen. Ein Hinweis ist keine Beratung, sondern ein Anlass, genauer hinzusehen.
          </p>
          <p>
            Du siehst bei jeder Regel, auf welche laufenden Verträge sie gerade zutrifft, auch wenn sie ausgeschaltet ist. So erkennst du, was eine
            Änderung bewirkt.
          </p>
          {!isAdmin && <p>Ändern können nur Verwalter.</p>}
        </div>
      </Card>
    </>
  );
}

function RuleCard({ rule, isAdmin }: { rule: CheckRule; isAdmin: boolean }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState(false);
  const saved = (updated: CheckRule) => {
    client.setQueryData<CheckRule[]>(["check-rules"], (list) => list?.map((r) => (r.id === updated.id ? updated : r)));
    client.invalidateQueries({ queryKey: ["contracts"] });
  };
  const toggle = useMutation({
    mutationFn: () => put<CheckRule>(`/check-rules/${rule.id}`, { ...pick(rule), enabled: !rule.enabled }),
    onSuccess: saved,
  });
  const count = rule.matches.length;

  return (
    <Card>
      <div className="flex items-start gap-3">
        <h3 className="min-w-0 flex-1 text-[17px] font-semibold tracking-tight">{rule.label}</h3>
        <Switch
          checked={rule.enabled}
          disabled={!isAdmin || toggle.isPending}
          onChange={() => toggle.mutate()}
          label={rule.enabled ? "Aktiv" : "Aus"}
        />
      </div>
      {rule.description && <p className="mt-1 text-sm text-muted">{rule.description}</p>}
      <ErrorText error={toggle.error} />

      {editing ? (
        <RuleForm rule={rule} onDone={() => setEditing(false)} onSaved={saved} />
      ) : (
        <>
          <p className="mt-4 mb-1.5 text-[13px] font-medium text-muted">So steht es am Vertrag</p>
          <p
            className={`flex items-start gap-2 rounded-[var(--radius-control)] px-4 py-3 text-sm ${
              !rule.enabled ? "bg-canvas text-muted" : SAVING_KINDS.includes(rule.kind) ? "bg-accent-soft text-accent-ink" : "bg-soon-soft text-[#7a5206]"
            }`}
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
            {rule.message}
          </p>

          <div className="mt-4">
            <p className="text-sm font-medium">
              {count === 0
                ? "Trifft derzeit auf keinen laufenden Vertrag zu."
                : `${rule.enabled ? "Trifft" : "Würde"} derzeit auf ${count === 1 ? "einen Vertrag" : `${count} Verträge`} ${
                    rule.enabled ? "zu" : "zutreffen"
                  }:`}
            </p>
            {count > 0 && (
              <ul className="mt-1.5 flex flex-wrap gap-1.5">
                {rule.matches.map((m) => (
                  <li key={m.id} className="max-w-full">
                    <Link
                      to={`/vertraege/${m.id}`}
                      className="inline-block max-w-full truncate rounded-full border border-line px-3 py-1 text-sm hover:border-accent hover:text-accent-ink"
                    >
                      {m.title}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {isAdmin && (
            <div className="mt-5">
              <Button variant="secondary" onClick={() => setEditing(true)}>
                <Pencil className="h-4 w-4" /> Regel bearbeiten
              </Button>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

function RuleForm({ rule, onDone, onSaved }: { rule: CheckRule; onDone: () => void; onSaved: (r: CheckRule) => void }) {
  const [label, setLabel] = useState(rule.label);
  const [message, setMessage] = useState(rule.message);
  const [params, setParams] = useState<Record<string, unknown>>(rule.params);
  const known = rule.kind === CONSUMER_AUTO_RENEWAL;
  const exempt = (params.exempt_areas as string[] | undefined) ?? [];

  const save = useMutation({
    mutationFn: () => put<CheckRule>(`/check-rules/${rule.id}`, { label, message, params, enabled: rule.enabled }),
    onSuccess: (updated) => {
      onSaved(updated);
      onDone();
    },
  });
  const reset = useMutation({
    mutationFn: () => post<CheckRule>(`/check-rules/${rule.id}/reset`, {}),
    onSuccess: (updated) => {
      onSaved(updated);
      onDone();
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }
  const num = (key: string, fallback: number) => (params[key] as number | undefined) ?? fallback;
  const setNum = (key: string) => (v: string) => setParams({ ...params, [key]: v === "" ? "" : Number(v) });
  const chosenAreas = (params.areas as string[] | undefined) ?? [];

  return (
    <form onSubmit={submit} className="mt-4 space-y-4">
      <TextInput label="Name der Regel" value={label} onChange={setLabel} required />
      <TextArea label="Hinweistext am Vertrag" value={message} onChange={setMessage} />
      {known && (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            <TextInput
              label="Stichtag (Vertrag geschlossen ab)"
              type="date"
              value={(params.since as string) ?? ""}
              onChange={(v) => setParams({ ...params, since: v })}
              required
            />
            <TextInput
              label="Höchste Kündigungsfrist in Monaten"
              type="number"
              value={(params.max_notice_months as number | undefined) ?? 1}
              onChange={(v) => setParams({ ...params, max_notice_months: v === "" ? "" : Number(v) })}
              hint="Längere Fristen lösen den Hinweis aus; 4 Wochen zählen als 1 Monat."
              required
            />
          </div>
          <AreaChips
            legend="Ausgenommene Bereiche"
            hint="Verträge in diesen Bereichen werden nicht geprüft (z. B. Versicherungen mit eigenen Regeln)."
            selected={exempt}
            onChange={(next) => setParams({ ...params, exempt_areas: next })}
          />
        </>
      )}
      {rule.kind === "double_insurance" && (
        <TypeChips selected={(params.types as string[] | undefined) ?? []} onChange={(next) => setParams({ ...params, types: next })} />
      )}
      {rule.kind === "usage_review" && (
        <AreaChips
          legend="Geprüfte Bereiche"
          hint="In diesen Bereichen fragt Kontor nach, ob ihr den Vertrag noch nutzt."
          selected={chosenAreas}
          onChange={(next) => setParams({ ...params, areas: next })}
        />
      )}
      {rule.kind === "usage_review" && (
        <TextInput
          label="Nachfragen nach (Monaten ohne „Behalten“)"
          type="number"
          value={num("months", 12)}
          onChange={setNum("months")}
          required
        />
      )}
      {rule.kind === "price_increase" && (
        <div className="grid gap-4 sm:grid-cols-2">
          <TextInput label="Hinweis ab Erhöhung um (%)" type="number" value={num("percent", 10)} onChange={setNum("percent")} required />
          <TextInput label="Verglichen mit dem Preis vor (Monaten)" type="number" value={num("months", 12)} onChange={setNum("months")} required />
        </div>
      )}
      {rule.kind === "price_above_benchmark" && (
        <p className="text-sm text-muted">
          Die Vergleichswerte pflegst du je Vertragsart unter{" "}
          <Link to="/stammdaten?reiter=types" className="text-accent-ink underline underline-offset-4">
            Stammdaten → Vertragsarten
          </Link>
          .
        </p>
      )}
      <ErrorText error={save.error ?? reset.error} />
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={save.isPending || !label.trim() || !message.trim()}>
          Änderungen speichern
        </Button>
        <Button type="button" variant="ghost" onClick={onDone}>
          Abbrechen
        </Button>
        {rule.has_default && (
          <Button
            type="button"
            variant="link"
            className="sm:ml-auto"
            disabled={reset.isPending}
            onClick={() => {
              if (confirm("Name, Hinweistext und Einstellungen auf die Vorgabe zurücksetzen?")) reset.mutate();
            }}
          >
            <RotateCcw className="h-3.5 w-3.5" /> Auf Vorgabe zurücksetzen
          </Button>
        )}
      </div>
    </form>
  );
}

function Switch({ checked, disabled, onChange, label }: { checked: boolean; disabled?: boolean; onChange: () => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={`Regel ${checked ? "ausschalten" : "einschalten"}`}
      disabled={disabled}
      onClick={onChange}
      className="flex shrink-0 items-center gap-2 text-sm text-muted disabled:cursor-default"
    >
      <span className={`relative h-6 w-10 rounded-full transition-colors ${checked ? "bg-accent" : "bg-line"}`}>
        <span
          className={`absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${checked ? "translate-x-4" : ""}`}
        />
      </span>
      {label}
    </button>
  );
}

const pick = (r: CheckRule) => ({ label: r.label, message: r.message, params: r.params });

function AreaChips({
  legend,
  hint,
  selected,
  onChange,
}: {
  legend: string;
  hint: string;
  selected: string[];
  onChange: (next: string[]) => void;
}) {
  const areas = useAreas();
  return (
    <fieldset>
      <legend className="mb-1.5 text-[13px] font-medium text-muted">{legend}</legend>
      <div className="flex flex-wrap gap-1.5">
        {(areas.data ?? []).map((a) => {
          const on = selected.includes(a.key);
          return (
            <button
              type="button"
              key={a.key}
              aria-pressed={on}
              onClick={() => onChange(on ? selected.filter((k) => k !== a.key) : [...selected, a.key])}
              className={`rounded-full px-3 py-1 text-sm transition-colors ${
                on ? "bg-ink text-white" : "border border-line bg-surface text-muted hover:text-ink"
              }`}
            >
              {a.name}
            </button>
          );
        })}
      </div>
      <p className="mt-1 text-xs text-muted">{hint}</p>
    </fieldset>
  );
}

function TypeChips({ selected, onChange }: { selected: string[]; onChange: (next: string[]) => void }) {
  const types = useContractTypes();
  const lower = selected.map((n) => n.toLowerCase());
  return (
    <fieldset>
      <legend className="mb-1.5 text-[13px] font-medium text-muted">Geprüfte Vertragsarten</legend>
      <div className="flex flex-wrap gap-1.5">
        {(types.data ?? []).map((t) => {
          const on = lower.includes(t.name.toLowerCase());
          return (
            <button
              type="button"
              key={t.id}
              aria-pressed={on}
              onClick={() => onChange(on ? selected.filter((n) => n.toLowerCase() !== t.name.toLowerCase()) : [...selected, t.name])}
              className={`rounded-full px-3 py-1 text-sm transition-colors ${
                on ? "bg-ink text-white" : "border border-line bg-surface text-muted hover:text-ink"
              }`}
            >
              {t.name}
            </button>
          );
        })}
      </div>
      <p className="mt-1 text-xs text-muted">
        Arten, bei denen ein Vertrag je Person oder Objekt normalerweise reicht. Zusatzversicherungen (Zahn, Brille) oder mehrere Lebensversicherungen sind
        oft gewollt und deshalb nicht vorausgewählt.
      </p>
    </fieldset>
  );
}
