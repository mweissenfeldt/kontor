export type Area =
  | "energy"
  | "insurance"
  | "housing"
  | "mobility"
  | "communication"
  | "finance"
  | "leisure"
  | "health";

export const AREA_LABELS: Record<Area, string> = {
  energy: "Energie",
  insurance: "Absicherung",
  housing: "Wohnen",
  mobility: "Mobilität",
  communication: "Kommunikation",
  finance: "Finanzen",
  leisure: "Freizeit",
  health: "Gesundheit",
};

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
}

export type NoticeUnit = "days" | "weeks" | "months";
export type NoticeBasis = "term_end" | "month_end" | "quarter_end" | "anytime";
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
  deadline: {
    term_end: string | null;
    last_cancellation_day: string | null;
    days_left: number | null;
    traffic_light: TrafficLight;
    rule: string;
    cancelled: boolean;
  };
  hints: string[];
  field_sources: Record<string, string>;
  can_edit: boolean;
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
