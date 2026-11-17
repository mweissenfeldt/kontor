import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Loader2, Search, Send } from "lucide-react";
import { useEffect, useState } from "react";

import { api, post } from "../api";
import { TextInput } from "../components/form";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { type Contract, formatDateTime, formatMoney } from "../types";

type Offer = {
  provider: string;
  tariff: string;
  unit_price: string | null;
  base_price_month: string | null;
  monthly_price: string | null;
  yearly_cost: string | null;
  estimated: boolean;
  term_months: number | null;
  price_guarantee_months: number | null;
  source_url: string;
  note: string;
  saving_yearly: string | null;
};

type Search = {
  id: string;
  status: "running" | "done" | "failed";
  error: string | null;
  query: Record<string, string | number>;
  offers: Offer[];
  current_yearly: string | null;
  created_at: string;
  finished_at: string | null;
};

type Tariffs = {
  available: boolean;
  can_start: boolean;
  postcode: string | null;
  preview: Record<string, string | number>;
  latest: Search | null;
};

const LABELS: Record<string, string> = {
  contract_type: "Vertragsart",
  postcode: "Postleitzahl",
  yearly_kwh: "Jahresverbrauch",
  monthly_cost_eur: "Kosten pro Monat",
  unit_price_eur_kwh: "Arbeitspreis",
  base_price_eur_month: "Grundpreis",
};

function value(key: string, v: string | number): string {
  if (key === "yearly_kwh") return `${Number(v).toLocaleString("de-DE")} kWh`;
  if (key === "unit_price_eur_kwh") return `${(Number(v) * 100).toLocaleString("de-DE", { maximumFractionDigits: 2 })} ct/kWh`;
  if (key === "monthly_cost_eur" || key === "base_price_eur_month") return `${formatMoney(String(v))} im Monat`;
  return String(v);
}

function Sent({ data }: { data: Record<string, string | number> }) {
  return (
    <dl className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-x-3 gap-y-1 text-sm sm:grid-cols-[160px_minmax(0,1fr)]">
      {Object.entries(data).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted">{LABELS[k] ?? k}</dt>
          <dd>{value(k, v)}</dd>
        </div>
      ))}
    </dl>
  );
}

function OfferCard({ offer }: { offer: Offer }) {
  const saving = offer.saving_yearly ? Number(offer.saving_yearly) : null;
  return (
    <li className="rounded-[var(--radius-control)] border border-line p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="font-semibold">{offer.provider}</p>
          {offer.tariff && <p className="text-sm text-muted">{offer.tariff}</p>}
        </div>
        {saving !== null && (
          <span
            className={`rounded-full px-2.5 py-1 text-sm font-medium ${
              saving > 0 ? "bg-ok-soft text-ok" : "bg-unknown-soft text-muted"
            }`}
          >
            {saving > 0 ? `etwa ${formatMoney(offer.saving_yearly)} günstiger im Jahr` : "nicht günstiger"}
          </span>
        )}
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-4">
        {offer.yearly_cost && (
          <div>
            <dt className="text-muted">Pro Jahr{offer.estimated ? " (gerechnet)" : ""}</dt>
            <dd className="tabular font-medium">{formatMoney(offer.yearly_cost)}</dd>
          </div>
        )}
        {offer.unit_price && (
          <div>
            <dt className="text-muted">Arbeitspreis</dt>
            <dd className="tabular">{value("unit_price_eur_kwh", offer.unit_price)}</dd>
          </div>
        )}
        {offer.base_price_month && (
          <div>
            <dt className="text-muted">Grundpreis</dt>
            <dd className="tabular">{formatMoney(offer.base_price_month)} im Monat</dd>
          </div>
        )}
        {offer.monthly_price && (
          <div>
            <dt className="text-muted">Pro Monat</dt>
            <dd className="tabular">{formatMoney(offer.monthly_price)}</dd>
          </div>
        )}
        {offer.term_months && (
          <div>
            <dt className="text-muted">Laufzeit</dt>
            <dd>{offer.term_months} Monate</dd>
          </div>
        )}
        {offer.price_guarantee_months && (
          <div>
            <dt className="text-muted">Preisgarantie</dt>
            <dd>{offer.price_guarantee_months} Monate</dd>
          </div>
        )}
      </dl>
      {offer.note && <p className="mt-2 text-sm text-muted">{offer.note}</p>}
      <a
        href={offer.source_url}
        target="_blank"
        rel="noreferrer noopener"
        className="mt-2 inline-flex max-w-full items-center gap-1 text-sm font-medium text-accent-ink hover:underline"
      >
        <ExternalLink className="h-3.5 w-3.5 shrink-0" />
        <span className="truncate">Quelle: {new URL(offer.source_url).hostname}</span>
      </a>
    </li>
  );
}

/** Vertrag → Tarifvergleich: research via Hermes, only on request (SPEC Stufe 4). */
export function TariffTab({ contract }: { contract: Contract }) {
  const client = useQueryClient();
  const key = ["tariffs", contract.id];
  const data = useQuery({
    queryKey: key,
    queryFn: () => api<Tariffs>(`/contracts/${contract.id}/tariffs`),
    refetchInterval: (q) => (q.state.data?.latest?.status === "running" ? 5000 : false),
  });
  const [postcode, setPostcode] = useState("");
  const [kwh, setKwh] = useState("");
  useEffect(() => {
    if (data.data?.postcode && !postcode) setPostcode(data.data.postcode);
  }, [data.data, postcode]);
  const start = useMutation({
    mutationFn: () =>
      post<Search>(`/contracts/${contract.id}/tariffs`, {
        postcode: postcode || null,
        yearly_kwh: kwh ? Number(kwh) : null,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: key }),
  });

  if (data.isPending) return null;
  if (data.error) return <ErrorText error={data.error} />;
  const t = data.data!;
  const latest = t.latest;
  const preview = {
    ...t.preview,
    ...(postcode ? { postcode } : {}),
    ...(kwh ? { yearly_kwh: Number(kwh) } : {}),
  };
  const energy = ["Strom", "Gas", "Fernwärme"].includes(String(t.preview.contract_type));
  if (!postcode) delete (preview as Record<string, unknown>).postcode;
  const running = latest?.status === "running";

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <Card
        title="Alternativen suchen"
        description="Hermes recherchiert im Web zwei bis drei günstigere Tarife mit Quelle. Das ist Recherche, kein verbindliches Angebot."
      >
        {!t.available ? (
          <p className="text-sm text-muted">Hermes ist noch nicht angebunden.</p>
        ) : (
          <>
            <p className="mb-2 flex items-center gap-1.5 text-sm font-medium">
              <Send className="h-4 w-4 text-accent" strokeWidth={2} />
              Nur diese Angaben verlassen Kontor:
            </p>
            <Sent data={preview} />
            <p className="mt-2 text-xs text-muted">
              Kein Name, keine Vertragsnummer, kein Anbieterkonto.
            </p>
            {t.can_start ? (
              <div className="mt-4 space-y-3">
                <TextInput
                  label="Postleitzahl"
                  value={postcode}
                  onChange={(v) => setPostcode((v ?? "").replace(/\D/g, "").slice(0, 5))}
                  hint="Vorschlag aus der Absenderanschrift; leer lassen, wenn die PLZ keine Rolle spielt"
                />
                {energy && !t.preview.yearly_kwh && (
                  <TextInput
                    label="Jahresverbrauch in kWh"
                    value={kwh}
                    onChange={(v) => setKwh((v ?? "").replace(/\D/g, "").slice(0, 6))}
                    hint="Von der letzten Jahresabrechnung. Kontor hat für diesen Vertrag keine Zählerstände."
                  />
                )}
                <Button disabled={running || start.isPending} onClick={() => start.mutate()} className="gap-2">
                  <Search className="h-4 w-4" strokeWidth={2} />
                  Alternativen suchen
                </Button>
                <p className="text-xs text-muted">
                  Dauert etwa fünf Minuten. Hermes nutzt dafür Claude mit Websuche; jede Suche
                  kostet einige Dollar über den Anthropic-Zugang.
                </p>
                <ErrorText error={start.error} />
              </div>
            ) : (
              <p className="mt-4 text-sm text-muted">Eine Suche starten dürfen Verwalter.</p>
            )}
          </>
        )}
      </Card>

      <Card title="Ergebnis">
        {!latest ? (
          <p className="text-sm text-muted">Noch keine Suche für diesen Vertrag.</p>
        ) : running ? (
          <p className="flex items-start gap-3 rounded-[var(--radius-control)] bg-canvas p-4 text-sm">
            <Loader2 className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-accent" />
            <span>
              Hermes recherchiert seit {formatDateTime(latest.created_at)}.
              <span className="block text-muted">
                Du kannst die Seite verlassen; das Ergebnis steht danach hier.
              </span>
            </span>
          </p>
        ) : (
          <div className="space-y-3">
            <p className="text-sm text-muted">
              Stand {formatDateTime(latest.finished_at ?? latest.created_at)}
              {latest.current_yearly && `, aktuell ${formatMoney(latest.current_yearly)} im Jahr`}.
              Preise und Boni vor einem Wechsel beim Anbieter prüfen.
            </p>
            {latest.error && <p className="text-sm text-urgent">{latest.error}</p>}
            {latest.offers.length > 0 && (
              <ul className="space-y-3">
                {latest.offers.map((o, i) => (
                  <OfferCard key={i} offer={o} />
                ))}
              </ul>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
