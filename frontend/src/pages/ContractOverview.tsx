import { useState, type ReactNode } from "react";
import { Check, Copy, Info, Pencil } from "lucide-react";

import { daysPhrase, LIGHT } from "../components/TrafficLight";
import {
  type Contract,
  type ContractType,
  type FieldDefinition,
  formatDate,
  formatMoney,
  type HouseholdObject,
  type Price,
  STATUS_LABELS,
  TAX_CATEGORIES,
} from "../types";

export type Section = "terms" | "payment" | "data" | "custom" | "notes";

const FREQUENCY_WORDS: Record<number, string> = {
  1: "monatlich",
  2: "alle zwei Monate",
  3: "vierteljährlich",
  6: "halbjährlich",
  12: "jährlich",
};
const UNIT_WORDS: Record<string, [string, string]> = {
  days: ["Tag", "Tage"],
  weeks: ["Woche", "Wochen"],
  months: ["Monat", "Monate"],
};
const BASIS_WORDS: Record<string, string> = {
  term_end: "zum Laufzeitende",
  month_end: "zum Monatsende",
  quarter_end: "zum Quartalsende",
  anytime: "jederzeit",
  none: "",
};
const FIXED_KINDS = new Set(["premium", "installment", "base_price"]);

const today = () => new Date().toISOString().slice(0, 10);

export function frequencyWord(months: number | null): string {
  if (!months) return "";
  return FREQUENCY_WORDS[months] ?? `alle ${months} Monate`;
}

function months(n: number): string {
  if (n % 12 === 0 && n >= 12) return n === 12 ? "1 Jahr" : `${n / 12} Jahre`;
  return n === 1 ? "1 Monat" : `${n} Monate`;
}

/** Current fixed prices (premium, installment, base price), one per kind. */
function currentFixed(prices: Price[]): Price[] {
  const now = today();
  const latest = new Map<string, Price>();
  for (const p of prices) {
    if (!FIXED_KINDS.has(p.kind) || p.valid_from > now) continue;
    const seen = latest.get(p.kind);
    if (!seen || p.valid_from > seen.valid_from) latest.set(p.kind, p);
  }
  return [...latest.values()];
}

/** What one payment costs: the stored price if it matches the payment rhythm, else monthly × rhythm. */
export function paymentAmount(contract: Contract): number | null {
  const every = contract.payment_frequency_months ?? 1;
  const fixed = currentFixed(contract.prices);
  if (fixed.length > 0 && fixed.every((p) => p.interval_months === every)) {
    return fixed.reduce((sum, p) => sum + Number(p.amount), 0);
  }
  return contract.monthly_cost === null ? null : Number(contract.monthly_cost) * every;
}

/** "jährlich am 1.3.", "vierteljährlich, z. B. am 15.1.", "monatlich am 15." */
function dueWords(contract: Contract): string | null {
  const due = contract.payment_due_date;
  if (!due) return null;
  const [, m, d] = due.split("-").map(Number);
  const every = contract.payment_frequency_months ?? 1;
  if (every === 1) return `monatlich am ${d}.`;
  if (every === 12) return `jährlich am ${d}.${m}.`;
  return `${frequencyWord(every)}, z. B. am ${d}.${m}.`;
}

export function nextStep(contract: Contract): string {
  const d = contract.deadline;
  const rare = (contract.payment_frequency_months ?? 1) > 1;
  if (contract.status === "ended") return "Nichts mehr zu tun, der Vertrag ist beendet.";
  if (d.cancelled || contract.status === "cancelled")
    return contract.cancellation_confirmed_on
      ? "Nichts mehr zu tun. Prüfe nach dem Ende, ob keine Abbuchungen mehr kommen."
      : "Kündigungsbestätigung prüfen und in Paperless ablegen.";
  if (d.not_cancellable)
    return "Nichts zu entscheiden. Die Zahlungen stehen in der Liquiditätsvorschau unter Kosten.";
  if (d.last_cancellation_day && contract.cost_of_inaction)
    return `Entscheiden, ob der Vertrag bleibt. Ohne Kündigung ${
      d.prepaid ? "ist die nächste Zahlung" : "kostet die nächste Verlängerung"
    } ${formatMoney(contract.cost_of_inaction)}.`;
  if (d.last_cancellation_day) return "Preis erfassen, dann zeigt Kontor die Kosten einer Verlängerung.";
  return rare
    ? "Vertragsbeginn oder „Fällig am“ und Kündigungsfrist eintragen."
    : "Vertragsbeginn und Kündigungsfrist eintragen.";
}

// --- key facts ------------------------------------------------------------------------

function Fact({
  label,
  children,
  sub,
  tone,
}: {
  label: string;
  children: ReactNode;
  sub?: ReactNode;
  tone?: string;
}) {
  return (
    <div className="min-w-0 p-4 md:p-5">
      <p className="flex items-center gap-1.5 text-[13px] text-muted">
        {tone && <span className={`h-2 w-2 shrink-0 rounded-full ${tone}`} />}
        {label}
      </p>
      <div className="tabular mt-1 text-[19px] leading-snug font-semibold tracking-tight md:text-[22px]">
        {children}
      </div>
      {sub && <p className="mt-1 text-[13px] leading-snug text-muted">{sub}</p>}
    </div>
  );
}

export function KeyFacts({ contract }: { contract: Contract }) {
  const d = contract.deadline;
  const every = contract.payment_frequency_months ?? 1;
  const amount = paymentAmount(contract);
  const light = LIGHT[d.traffic_light];

  const endsOn = contract.cancelled_to ?? d.term_end;
  const deadline =
    contract.status === "ended"
      ? { main: "beendet", sub: endsOn ? `seit ${formatDate(endsOn)}` : null }
      : d.cancelled || contract.status === "cancelled"
        ? { main: "gekündigt", sub: endsOn ? `zum ${formatDate(endsOn)}` : null }
        : d.not_cancellable
          ? { main: "nicht kündbar", sub: "Steuer oder Gebühr" }
          : d.last_cancellation_day
        ? {
            main: formatDate(d.last_cancellation_day),
            sub: [daysPhrase(d.days_left), d.term_end && `Laufzeit bis ${formatDate(d.term_end)}`]
              .filter(Boolean)
              .join(" · "),
          }
        : { main: "unbekannt", sub: "Beginn oder Frist fehlt" };

  return (
    <section
      aria-label="Auf einen Blick"
      className="grid grid-cols-2 divide-line overflow-hidden rounded-[var(--radius-panel)] border border-line bg-surface max-md:[&>*:nth-child(-n+2)]:border-b max-md:[&>*:nth-child(1)]:border-r max-md:[&>*:nth-child(3)]:col-span-2 md:grid-cols-3 md:divide-x"
    >
      <Fact
        label="Beitrag"
        sub={
          amount === null
            ? "Preis fehlt"
            : every > 1 && contract.monthly_cost
              ? `entspricht ${formatMoney(contract.monthly_cost)} im Monat`
              : contract.payment_method || undefined
        }
      >
        {amount === null ? (
          <span className="text-muted">–</span>
        ) : (
          <>
            {formatMoney(amount.toFixed(2))}
            <span className="ml-1.5 text-[14px] font-normal text-muted">{frequencyWord(every) || "monatlich"}</span>
          </>
        )}
      </Fact>
      <Fact
        label="Nächste Zahlung"
        sub={
          contract.next_payment_due
            ? contract.payment_due_date
              ? dueWords(contract)
              : "angenommen zum Monatsersten"
            : every > 1
              ? "„Fällig am“ fehlt"
              : amount !== null
                ? "monatlich, Tag nicht erfasst"
                : undefined
        }
      >
        {contract.next_payment_due ? (
          formatDate(contract.next_payment_due)
        ) : (
          <span className="text-muted">–</span>
        )}
      </Fact>
      <Fact label="Kündigen bis" sub={deadline.sub} tone={light.dot}>
        {deadline.main}
      </Fact>
    </section>
  );
}

// --- read view ------------------------------------------------------------------------

function Row({
  label,
  children,
  missing,
  copy,
}: {
  label: string;
  children?: ReactNode;
  missing?: boolean;
  copy?: string | null;
}) {
  const empty = children === null || children === undefined || children === "" || children === false;
  return (
    <div className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-3 py-2.5 sm:grid-cols-[180px_minmax(0,1fr)]">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="flex min-w-0 items-start gap-2 text-[15px] break-words">
        {empty ? (
          missing ? (
            <span className="rounded-full bg-soon-soft px-2 py-0.5 text-[13px] font-medium text-[#8a5b07]">fehlt</span>
          ) : (
            <span className="text-muted">–</span>
          )
        ) : (
          <span className="min-w-0">{children}</span>
        )}
        {copy && <CopyButton text={copy} />}
      </dd>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      title="Kopieren"
      aria-label="Kopieren"
      onClick={() => {
        navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        });
      }}
      className="mt-0.5 shrink-0 text-muted hover:text-ink"
    >
      {done ? <Check className="h-4 w-4 text-ok" strokeWidth={2} /> : <Copy className="h-4 w-4" strokeWidth={1.75} />}
    </button>
  );
}

function Block({
  title,
  onEdit,
  children,
  footer,
}: {
  title: string;
  onEdit?: () => void;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <section className="min-w-0 rounded-[var(--radius-panel)] border border-line bg-surface px-5 pt-4 pb-3 md:px-6">
      <div className="flex items-center justify-between gap-3 border-b border-line pb-3">
        <h2 className="text-[17px] font-semibold tracking-tight">{title}</h2>
        {onEdit && (
          <button
            type="button"
            onClick={onEdit}
            className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-sm text-accent-ink hover:bg-accent-soft"
          >
            <Pencil className="h-3.5 w-3.5" strokeWidth={2} />
            Bearbeiten
          </button>
        )}
      </div>
      <dl className="divide-y divide-line">{children}</dl>
      {footer}
    </section>
  );
}

function customValue(def: FieldDefinition, value: unknown): ReactNode {
  if (value === null || value === undefined || value === "") return null;
  if (def.type === "bool") return value === true ? "ja" : "nein";
  if (def.type === "date") return formatDate(String(value));
  if (def.type === "money") return formatMoney(String(value));
  if (def.type === "number") {
    const n = Number(value);
    return Number.isFinite(n) ? n.toLocaleString("de-DE") + (def.unit ? ` ${def.unit}` : "") : String(value);
  }
  return String(value) + (def.unit && def.type !== "text" ? ` ${def.unit}` : "");
}

export function ContractDetails({
  contract,
  type,
  objects,
  onEdit,
}: {
  contract: Contract;
  type: ContractType | undefined;
  objects: HouseholdObject[] | undefined;
  onEdit?: (section: Section) => void;
}) {
  const c = contract;
  const d = c.deadline;
  const every = c.payment_frequency_months ?? 1;
  const edit = (s: Section) => (onEdit ? () => onEdit(s) : undefined);
  const notice =
    c.notice_amount !== null && c.notice_unit
      ? `${c.notice_amount} ${UNIT_WORDS[c.notice_unit][c.notice_amount === 1 ? 0 : 1]} ${BASIS_WORDS[c.notice_basis] ?? ""}`.trim()
      : c.notice_basis === "anytime"
        ? "jederzeit"
        : null;
  const cancellable = !d.not_cancellable;
  const typeDefaults = Object.values(c.field_sources ?? {}).includes("type_default");
  const objectNames = (objects ?? []).filter((o) => c.object_ids.includes(o.id)).map((o) => o.label);
  const defs = type?.field_definitions ?? [];
  const amount = paymentAmount(c);
  const tax = c.tax_category ? TAX_CATEGORIES[c.tax_category] : null;

  return (
    <div className="grid items-start gap-4 xl:grid-cols-2">
      <Block
        title="Laufzeit und Kündigung"
        onEdit={edit("terms")}
        footer={
          (d.rule || typeDefaults) && (
            <div className="mt-2 space-y-2 border-t border-line pt-3 pb-1">
              {d.rule && <p className="text-sm text-muted">{d.rule}</p>}
              {typeDefaults && (
                <p className="flex items-start gap-2 rounded-[var(--radius-control)] bg-accent-soft px-3 py-2 text-sm text-accent-ink">
                  <Info className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
                  Laufzeit und Frist sind Vorschläge der Vertragsart. Bitte mit den Unterlagen abgleichen.
                </p>
              )}
            </div>
          )
        }
      >
        <Row label="Beginn" missing={cancellable && !d.prepaid}>
          {c.start_date && formatDate(c.start_date)}
          {d.assumed_start && !c.start_date && "angenommen aus „Fällig am“"}
        </Row>
        <Row label="Mindestlaufzeit">{c.min_term_months > 0 && months(c.min_term_months)}</Row>
        <Row label="Verlängerung">
          {cancellable && (c.renewal_months ? `um ${months(c.renewal_months)}` : "unbefristet")}
        </Row>
        <Row label="Kündigungsfrist" missing={cancellable}>
          {cancellable ? notice : "nicht kündbar"}
        </Row>
        <Row label="Laufzeit endet">{d.term_end && formatDate(d.term_end)}</Row>
        {c.cancelled_to && <Row label="Gekündigt zum">{formatDate(c.cancelled_to)}</Row>}
        <Row label="Vertragsdatum">{c.contract_date && formatDate(c.contract_date)}</Row>
      </Block>

      <Block title="Zahlung" onEdit={edit("payment")}>
        <Row label="Beitrag" missing>
          {amount !== null && `${formatMoney(amount.toFixed(2))} ${frequencyWord(every) || "monatlich"}`}
        </Row>
        {every > 1 && <Row label="Im Monat">{c.monthly_cost && formatMoney(c.monthly_cost)}</Row>}
        <Row label="Fällig am" missing={every > 1}>
          {dueWords(c)}
        </Row>
        <Row label="Zahlungsweg">{c.payment_method}</Row>
        <Row label="Mandatsreferenz" copy={c.mandate_reference}>
          {c.mandate_reference}
        </Row>
        <Row label="Steuer">
          {tax && `${tax.label}${c.tax_share_percent !== 100 ? `, Anteil ${c.tax_share_percent} %` : ""}`}
        </Row>
      </Block>

      <Block title="Vertragsdaten" onEdit={edit("data")}>
        <Row label="Anbieter">{c.provider_name}</Row>
        <Row label="Vertragsart">{c.contract_type_name}</Row>
        <Row label="Vertragsnehmer">{c.holder_name}</Row>
        <Row label="Vertragsnummer" copy={c.contract_number}>
          {c.contract_number}
        </Row>
        <Row label="Kundennummer" copy={c.customer_number}>
          {c.customer_number}
        </Row>
        <Row label="Objekt">{objectNames.join(", ")}</Row>
        <Row label="Status">
          {STATUS_LABELS[c.status]}
          {c.is_private && <span className="text-muted"> · privat</span>}
        </Row>
      </Block>

      {defs.length > 0 && (
        <Block title={`Angaben ${type!.name}`} onEdit={edit("custom")}>
          {defs.map((def) => (
            <Row key={def.key} label={def.label}>
              {customValue(def, c.custom_fields[def.key])}
            </Row>
          ))}
        </Block>
      )}

      <Block title="Notizen" onEdit={edit("notes")}>
        <div className="py-2.5 text-[15px] whitespace-pre-line">
          {c.notes || <span className="text-muted">Keine Notizen.</span>}
        </div>
      </Block>
    </div>
  );
}
