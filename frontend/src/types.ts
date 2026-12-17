/** Key of an area (Bereich); names come from the master data (/api/areas). */
export type Area = string;

export interface AreaItem {
  id: string;
  key: string;
  name: string;
  position: number;
  type_count: number;
}

export interface CheckRule {
  id: string;
  kind: string;
  label: string;
  message: string;
  params: Record<string, unknown>;
  enabled: boolean;
  description: string;
  has_default: boolean;
  matches: { id: string; title: string }[];
}

export interface FieldDefinition {
  key: string;
  label: string;
  type: "text" | "number" | "money" | "date" | "bool" | "select";
  unit?: string;
  options?: string[];
}

export interface ContractType {
  id: string;
  name: string;
  area: Area;
  field_definitions: FieldDefinition[];
  default_terms: Partial<ContractInput>;
  benchmark_monthly?: string | null;
  benchmark_unit_price?: string | null;
}

export interface Person {
  id: string;
  name: string;
  birth_date: string | null;
  relationship_label: string | null;
  user_id: string | null;
}

export interface Provider {
  id: string;
  name: string;
  address: string | null;
  cancellation_address: string | null;
  email: string | null;
  phone: string | null;
  portal_url: string | null;
  iban: string | null;
  creditor_id: string | null;
}

export type ObjectKind = "property" | "vehicle" | "meter" | "device";

export const OBJECT_KIND_LABELS: Record<ObjectKind, string> = {
  property: "Immobilie",
  vehicle: "Fahrzeug",
  meter: "Zähler",
  device: "Gerät",
};

export interface HouseholdObject {
  id: string;
  kind: ObjectKind;
  label: string;
  identifier: string | null;
  medium: MeterMedium | null;
}

export type MeterMedium = "electricity" | "gas" | "water" | "heat";

export const MEDIUM_LABELS: Record<MeterMedium, string> = {
  electricity: "Strom",
  gas: "Gas",
  water: "Wasser",
  heat: "Wärme",
};

export interface MeterReadingItem {
  id: string;
  read_on: string;
  value: string;
  new_meter: boolean;
  source: string | null;
}

export interface MeterForecast {
  contract_id: string;
  contract_title: string;
  period_start: string;
  period_end: string;
  consumption_so_far: string | null;
  days_measured: number;
  projected_consumption: string | null;
  unit_price: string | null;
  base_price_month: string | null;
  installment_month: string | null;
  projected_cost: string | null;
  paid: string | null;
  balance: string | null;
  reliable: boolean;
  missing: string[];
  notes: string[];
}

export interface MeterItem {
  id: string;
  label: string;
  identifier: string | null;
  medium: MeterMedium | null;
  unit: string;
  readings: MeterReadingItem[];
  years: { year: number; consumption: string; complete: boolean }[];
  change_percent: number | null;
  forecast: MeterForecast | null;
}

export type NoticeUnit = "days" | "weeks" | "months";
export type NoticeBasis = "term_end" | "month_end" | "quarter_end" | "anytime" | "none";
export type TaxCategory =
  | "provision"
  | "retirement"
  | "work_expense"
  | "vehicle"
  | "household_service"
  | "craftsman"
  | "donation"
  | "business";

/** Same wording as app/domain/tax.py; hint shown under the selection. */
export const TAX_CATEGORIES: Record<TaxCategory, { label: string; hint: string }> = {
  provision: {
    label: "Vorsorgeaufwendungen (Versicherungen)",
    hint: "Haftpflicht, BU, Risikoleben, Unfall, Kranken-/Pflegezusatz. Kfz-Versicherung: nur Haftpflichtanteil als Anteil eintragen.",
  },
  retirement: { label: "Altersvorsorge (Basisrente, Riester)", hint: "Rürup in der Anlage Vorsorgeaufwand, Riester in der Anlage AV." },
  work_expense: { label: "Werbungskosten", hint: "Beruflich genutzte Verträge; beruflichen Anteil eintragen (Anlage N)." },
  vehicle: { label: "Fahrzeug (beruflicher/betrieblicher Anteil)", hint: "Kfz-Kosten mit dem beruflich oder betrieblich genutzten Anteil." },
  household_service: { label: "Haushaltsnahe Dienstleistungen (§ 35a)", hint: "Nur Lohn- und Fahrtkosten, unbar bezahlt; Anteil laut Rechnung." },
  craftsman: { label: "Handwerkerleistungen (§ 35a)", hint: "Etwa Heizungswartung: nur der Lohnanteil laut Rechnung als Anteil." },
  donation: { label: "Spenden und Mitgliedsbeiträge", hint: "Gemeinnützige Organisationen; Zuwendungsbestätigung aufbewahren." },
  business: { label: "Betriebsausgaben (Business)", hint: "Betrieblicher Anteil für die EÜR." },
};

export type ContractStatus = "draft" | "active" | "cancelled" | "ended";
export type PartyRole = "holder" | "insured" | "authorized" | "beneficiary";
export type PriceKind = "premium" | "installment" | "base_price" | "unit_price";
export type TrafficLight = "red" | "yellow" | "green" | "grey";

export const STATUS_LABELS: Record<ContractStatus, string> = {
  draft: "Entwurf",
  active: "Aktiv",
  cancelled: "Gekündigt",
  ended: "Beendet",
};

export const PRICE_KIND_LABELS: Record<PriceKind, string> = {
  premium: "Beitrag",
  installment: "Abschlag",
  base_price: "Grundpreis",
  unit_price: "Arbeitspreis",
};

export interface ContractInput {
  title: string;
  provider_id: string | null;
  contract_type_id: string | null;
  contract_number: string | null;
  customer_number: string | null;
  holder_person_id: string | null;
  status: ContractStatus;
  start_date: string | null;
  min_term_months: number;
  renewal_months: number | null;
  notice_amount: number | null;
  notice_unit: NoticeUnit | null;
  notice_basis: NoticeBasis;
  cancelled_to: string | null;
  contract_date: string | null;
  payment_frequency_months: number | null;
  payment_due_date: string | null;
  tax_category: TaxCategory | null;
  tax_share_percent: number;
  payment_method: string | null;
  mandate_reference: string | null;
  responsible_user_id: string | null;
  is_private: boolean;
  notes: string | null;
  custom_fields: Record<string, unknown>;
  parties: { person_id: string; role: PartyRole }[];
  object_ids: string[];
}

export interface Price {
  id: string;
  valid_from: string;
  amount: string;
  interval_months: number;
  kind: PriceKind;
  unit: string | null;
}

export interface Contract extends ContractInput {
  id: string;
  provider_name: string | null;
  contract_type_name: string | null;
  area: Area | null;
  holder_name: string | null;
  prices: Price[];
  monthly_cost: string | null;
  cost_of_inaction: string | null;
  next_payment_due: string | null;
  next_payment_amount: string | null;
  deadline: {
    term_end: string | null;
    last_cancellation_day: string | null;
    days_left: number | null;
    traffic_light: TrafficLight;
    rule: string;
    cancelled: boolean;
    prepaid: boolean;
    assumed_start: boolean;
    not_cancellable: boolean;
  };
  hints: string[];
  field_sources: Record<string, string>;
  decision: Decision | null;
  can_edit: boolean;
  cancellation_sent_on: string | null;
  cancellation_confirmed_on: string | null;
  optimizations: Optimization[];
}

export type OptimizationKind = "double_insurance" | "usage_review" | "price_increase" | "price_above_benchmark";

export interface Optimization {
  kind: OptimizationKind;
  label: string;
  message: string;
  detail: string;
  saving: string | null;
  related: { id: string; title: string }[];
}

export interface OptimizationOverview {
  total_saving: string;
  items: { contract_id: string; title: string; kind: OptimizationKind; label: string; detail: string; saving: string | null; related_titles: string[] }[];
}

export const emptyContract = (): ContractInput => ({
  title: "",
  provider_id: null,
  contract_type_id: null,
  contract_number: null,
  customer_number: null,
  holder_person_id: null,
  status: "active",
  start_date: null,
  min_term_months: 0,
  renewal_months: null,
  notice_amount: null,
  notice_unit: null,
  notice_basis: "term_end",
  cancelled_to: null,
  contract_date: null,
  payment_frequency_months: null,
  payment_due_date: null,
  tax_category: null,
  tax_share_percent: 100,
  payment_method: null,
  mandate_reference: null,
  responsible_user_id: null,
  is_private: false,
  notes: null,
  custom_fields: {},
  parties: [],
  object_ids: [],
});

const money = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });

export const formatMoney = (value: string | number | null) =>
  value === null ? "–" : money.format(Number(value));

export const formatDate = (value: string | null) =>
  value ? new Date(`${value}T00:00:00`).toLocaleDateString("de-DE") : "–";

export type DecisionKind = "keep" | "cancel" | "later";

export const DECISION_LABELS: Record<DecisionKind, string> = {
  keep: "Behalten",
  cancel: "Kündigen",
  later: "Später entscheiden",
};

export interface Decision {
  id: string;
  decision: DecisionKind;
  decided_on: string;
  note: string | null;
  follow_up_on: string | null;
  decided_by_name: string | null;
}

export type DeadlineKind =
  | "cancellation"
  | "special_cancellation"
  | "maintenance"
  | "inspection"
  | "expiry"
  | "price_guarantee_end"
  | "premium_adjustment"
  | "follow_up";

export const DEADLINE_KIND_LABELS: Record<DeadlineKind, string> = {
  cancellation: "Kündigungsfrist",
  special_cancellation: "Sonderkündigung",
  maintenance: "Wartung",
  inspection: "Prüfung / TÜV",
  expiry: "Ablauf",
  price_guarantee_end: "Ende Preisgarantie",
  premium_adjustment: "Beitragsanpassung",
  follow_up: "Wiedervorlage",
};

export interface DeadlineItem {
  id: string;
  contract_id: string;
  contract_title: string;
  kind: DeadlineKind;
  due_date: string;
  is_calculated: boolean;
  rule: string | null;
  status: "open" | "done" | "dismissed";
  can_edit: boolean;
}

export interface HistoryItem {
  at: string;
  user_name: string | null;
  field: string | null;
  old_value: string | null;
  new_value: string | null;
}

export interface ActivityItem extends HistoryItem {
  contract_id: string;
  contract_title: string;
}

export interface SavedView {
  id: string;
  name: string;
  config: Record<string, unknown>;
}

/** German names of contract fields, for change history. */
export const FIELD_LABELS: Record<string, string> = {
  title: "Bezeichnung",
  provider_id: "Anbieter",
  contract_type_id: "Vertragsart",
  contract_number: "Vertragsnummer",
  customer_number: "Kundennummer",
  holder_person_id: "Vertragsnehmer",
  status: "Status",
  start_date: "Beginn",
  min_term_months: "Mindestlaufzeit",
  renewal_months: "Verlängerung",
  notice_amount: "Kündigungsfrist",
  notice_unit: "Fristeinheit",
  notice_basis: "Fristart",
  cancellation_sent_on: "Kündigung verschickt",
  cancellation_confirmed_on: "Kündigung bestätigt",
  cancelled_to: "Gekündigt zum",
  contract_date: "Vertragsdatum",
  payment_frequency_months: "Zahlungsweise",
  payment_due_date: "Fällig am",
  tax_category: "Steuerkategorie",
  tax_share_percent: "Steuerlicher Anteil",
  payment_method: "Zahlungsweg",
  mandate_reference: "Mandatsreferenz",
  responsible_user_id: "Zuständig",
  is_private: "Privat",
  notes: "Notizen",
  custom_fields: "Zusatzfelder",
  price: "Preis",
  decision: "Entscheidung",
};

export const formatDateTime = (value: string) =>
  new Date(value).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" });

export type DocumentRole =
  | "contract"
  | "policy"
  | "invoice"
  | "premium_adjustment"
  | "cancellation_confirmation"
  | "cancellation_letter";

export const DOCUMENT_ROLE_LABELS: Record<DocumentRole, string> = {
  contract: "Vertrag",
  policy: "Police",
  invoice: "Rechnung",
  premium_adjustment: "Beitragsanpassung",
  cancellation_confirmation: "Kündigungsbestätigung",
  cancellation_letter: "Kündigungsschreiben",
};

export interface DocumentItem {
  id: string;
  title: string | null;
  role: DocumentRole;
  paperless_id: number | null;
  pending: boolean;
  paperless_url: string | null;
  error: string | null;
}

export interface IntegrationStatus {
  paperless: boolean;
  caldav: boolean;
  models: string[];
  paperless_public_url: string | null;
  open_jobs: number;
  failed_jobs: { kind: string; ref: string; attempts: number; last_error: string | null }[];
}

export type FieldStatus = "same" | "differs" | "new" | "only_kontor" | "empty";

export interface ExtractionField {
  key: string;
  label: string;
  current: string | number | boolean | null;
  value: string | number | null;
  source_text: string | null;
  confidence: number;
  verified: boolean;
  note: string | null;
  status: FieldStatus;
}

export interface Extraction {
  id: string;
  document_id: string;
  status: "running" | "done" | "failed";
  error: string | null;
  model: string;
  confidence: string | null;
  created_at: string;
  accepted_at: string | null;
  fields: ExtractionField[];
  holder_name: string | null;
}

export interface IntakeDocument {
  id: string;
  title: string | null;
  paperless_id: number | null;
  pending: boolean;
  created_at: string;
  extraction_status: "running" | "done" | "failed" | null;
}

export interface IntakeOverview {
  documents: IntakeDocument[];
  tagged: { paperless_id: number; title: string; created: string | null }[];
  tag: string;
  tag_error: string | null;
}

/** What is missing for deadlines, costs or the payment schedule; null if nothing. */
export function careReason(c: Contract): string | null {
  if (c.status === "ended") return null;
  const d = c.deadline;
  const rare = (c.payment_frequency_months ?? 1) > 1;
  if (!d.not_cancellable && !d.cancelled && !d.term_end) {
    if (c.notice_amount === null) return "Kündigungsfrist fehlt";
    if (rare && !c.start_date) return "Vertragsbeginn oder Fälligkeit fehlt";
    return "Vertragsbeginn fehlt";
  }
  if (!c.monthly_cost) return "Preis fehlt";
  if (rare && !c.payment_due_date) return "Fälligkeit fehlt";
  return null;
}

export interface PaymentItem {
  contract_id: string;
  title: string;
  due: string;
  amount: string;
  every_months: number;
  estimated: boolean;
}

export interface PaymentForecast {
  start: string;
  end: string;
  months: { month: string; total: string; payments: PaymentItem[] }[];
  total: string;
  unscheduled: { contract_id: string; title: string; every_months: number; amount: string }[];
  without_price: number;
}

export interface TaxRow {
  contract_id: string;
  title: string;
  provider_name: string | null;
  contract_number: string | null;
  paid: string;
  share_percent: number;
  deductible: string;
  from_bank: number;
  calculated: number;
  projected: number;
  estimated_without_schedule: boolean;
  documents: number;
}

export interface TaxOverview {
  year: number;
  complete: boolean;
  categories: {
    key: TaxCategory;
    label: string;
    form: string;
    hint: string;
    total: string;
    persons: { person: string; total: string; rows: TaxRow[] }[];
  }[];
  total: string;
  suggestions: { contract_id: string; title: string; contract_type_name: string | null; category: TaxCategory; label: string; can_edit: boolean }[];
}

/** Scan with the phone camera (see backend app/api/scans.py). */
export type Point = [number, number];

export interface ScanPage {
  id: string;
  position: number;
  confidence: string;
  detected_corners: Point[];
  corners: Point[] | null;
  auto: boolean;
  needs_review: boolean;
  enhanced: boolean;
  version: string;
}

export interface Scan {
  id: string;
  contract_id: string | null;
  role: DocumentRole;
  document_id: string | null;
  threshold: number;
  pages: ScanPage[];
}
