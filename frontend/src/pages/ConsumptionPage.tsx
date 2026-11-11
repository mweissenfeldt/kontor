import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Gauge, Loader2, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link } from "react-router-dom";

import { del, post, type Session } from "../api";
import { Card, PageTitle } from "../components/Layout";
import { Button, EmptyState, ErrorText } from "../components/ui";
import { useMeters } from "../queries";
import { formatDate, formatMoney, MEDIUM_LABELS, type MeterForecast, type MeterItem } from "../types";

const number = (value: string | number | null, digits = 0) =>
  value === null ? "–" : Number(value).toLocaleString("de-DE", { maximumFractionDigits: digits });

const today = () => new Date().toISOString().slice(0, 10);

/** Meters, readings, yearly consumption and the forecast of the current billing year. */
export function ConsumptionPage({ session }: { session: Session }) {
  const meters = useMeters();
  const canWrite = session.user.role !== "restricted";

  if (meters.isSuccess && meters.data.length === 0) {
    return (
      <>
        <PageTitle>Verbrauch</PageTitle>
        <EmptyState icon={Gauge} title="Noch keine Zähler">
          Lege unter{" "}
          <Link to="/stammdaten?reiter=objects" className="text-accent-ink underline underline-offset-4">
            Stammdaten → Objekte
          </Link>{" "}
          einen Zähler an (Typ „Zähler“, Sparte Strom, Gas, Wasser oder Wärme) und verknüpfe ihn am Energievertrag. Danach erfasst du hier die Zählerstände.
        </EmptyState>
      </>
    );
  }

  return (
    <>
      <PageTitle description="Zählerstände erfassen, Jahresverbrauch vergleichen und sehen, ob eine Nachzahlung droht.">Verbrauch</PageTitle>
      <ErrorText error={meters.error} />
      {meters.isPending && <Loader2 className="h-5 w-5 animate-spin text-accent" />}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {(meters.data ?? []).map((meter) => (
          <MeterCard key={meter.id} meter={meter} canWrite={canWrite} />
        ))}
      </div>
    </>
  );
}

function MeterCard({ meter, canWrite }: { meter: MeterItem; canWrite: boolean }) {
  const title = [meter.medium ? MEDIUM_LABELS[meter.medium] : null, meter.label].filter(Boolean).join(" · ");
  const last = meter.readings[0];
  return (
    <Card
      title={title}
      description={[meter.identifier && `Zähler ${meter.identifier}`, last && `zuletzt ${number(last.value, 3)} ${meter.unit} am ${formatDate(last.read_on)}`]
        .filter(Boolean)
        .join(" · ")}
    >
      <div className="space-y-6">
        {canWrite && <ReadingForm meter={meter} />}
        <Years meter={meter} />
        <Forecast meter={meter} forecast={meter.forecast} />
        <Readings meter={meter} canWrite={canWrite} />
      </div>
    </Card>
  );
}

function ReadingForm({ meter }: { meter: MeterItem }) {
  const client = useQueryClient();
  const [readOn, setReadOn] = useState(today());
  const [value, setValue] = useState("");
  const [newMeter, setNewMeter] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      post<MeterItem>(`/meters/${meter.id}/readings`, {
        read_on: readOn,
        value: value.replace(",", "."),
        new_meter: newMeter,
      }),
    onSuccess: (updated) => {
      client.setQueryData<MeterItem[]>(["meters"], (list) => list?.map((m) => (m.id === updated.id ? updated : m)));
      setValue("");
      setNewMeter(false);
    },
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    if (value.trim()) save.mutate();
  }
  return (
    <form onSubmit={submit} className="space-y-2 rounded-[var(--radius-control)] bg-canvas p-3">
      <div className="grid grid-cols-2 items-end gap-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto]">
        <label className="text-sm">
          <span className="mb-1 block text-xs text-muted">Datum</span>
          <input
            type="date"
            value={readOn}
            max={today()}
            onChange={(e) => setReadOn(e.target.value)}
            className="w-full rounded-[var(--radius-control)] border border-line bg-surface px-2.5 py-2 outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
          />
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-muted">Zählerstand in {meter.unit}</span>
          <input
            inputMode="decimal"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={meter.readings[0] ? number(meter.readings[0].value, 3) : "z. B. 12345,6"}
            className="w-full rounded-[var(--radius-control)] border border-line bg-surface px-2.5 py-2 outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
          />
        </label>
        <Button type="submit" disabled={!value.trim() || save.isPending} className="col-span-2 sm:col-span-1">
          Erfassen
        </Button>
      </div>
      <label className="flex items-center gap-2 text-xs text-muted">
        <input type="checkbox" checked={newMeter} onChange={(e) => setNewMeter(e.target.checked)} className="h-3.5 w-3.5 accent-[var(--color-accent)]" />
        Neuer Zähler (nach Zählerwechsel; die Zählung beginnt neu)
      </label>
      <ErrorText error={save.error} />
    </form>
  );
}

function Years({ meter }: { meter: MeterItem }) {
  const years = meter.years.slice(-4);
  if (years.length === 0) {
    return <p className="text-sm text-muted">Für den Jahresverbrauch braucht es mindestens zwei Zählerstände.</p>;
  }
  const max = Math.max(...years.map((y) => Number(y.consumption)), 1);
  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <h3 className="text-sm font-semibold">Verbrauch pro Jahr</h3>
        {meter.change_percent !== null && (
          <span className="text-xs text-muted">
            {meter.change_percent > 0 ? "+" : ""}
            {number(meter.change_percent, 1)} % gegenüber dem Vorjahr
          </span>
        )}
      </div>
      <ul className="space-y-1.5">
        {years.map((y) => (
          <li key={y.year} className="grid grid-cols-[3.5rem_minmax(0,1fr)_auto] items-center gap-3 text-sm">
            <span className="tabular text-muted">{y.year}</span>
            <span
              className={`h-3 rounded-r-[4px] ${y.complete ? "bg-accent/85" : "bg-accent/35"}`}
              style={{ width: `${Math.max((Number(y.consumption) / max) * 100, 1)}%` }}
              title={y.complete ? "ganzes Jahr" : "bis zum letzten Zählerstand"}
            />
            <span className="tabular w-28 text-right font-medium">
              {number(y.consumption)} {meter.unit}
              {!y.complete && <span className="block text-[11px] font-normal text-muted">bis jetzt</span>}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Forecast({ meter, forecast }: { meter: MeterItem; forecast: MeterForecast | null }) {
  if (!forecast) {
    return (
      <p className="text-sm text-muted">
        Für eine Hochrechnung den Zähler am Energievertrag als Objekt verknüpfen; Arbeitspreis und Abschlag kommen dann aus dem Vertrag.
      </p>
    );
  }
  const balance = forecast.balance === null ? null : Number(forecast.balance);
  return (
    <section className="rounded-[var(--radius-control)] border border-line p-4">
      <h3 className="text-sm font-semibold">
        Hochrechnung {formatDate(forecast.period_start)} – {formatDate(forecast.period_end)}
      </h3>
      <p className="text-xs text-muted">
        nach{" "}
        <Link to={`/vertraege/${forecast.contract_id}`} className="text-accent-ink hover:underline">
          {forecast.contract_title}
        </Link>
      </p>
      {forecast.projected_consumption === null ? (
        <p className="mt-2 text-sm text-muted">Noch zu wenige Zählerstände im Abrechnungsjahr.</p>
      ) : (
        <>
          {balance !== null && (
            <p className={`mt-3 text-[22px] font-semibold tracking-tight ${balance < 0 ? "text-urgent" : "text-ok"}`}>
              {balance < 0 ? `etwa ${formatMoney(-balance)} Nachzahlung` : `etwa ${formatMoney(balance)} Guthaben`}
            </p>
          )}
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
            <dt className="text-muted">Bisher</dt>
            <dd className="tabular text-right">
              {number(forecast.consumption_so_far)} {meter.unit} in {forecast.days_measured} Tagen
            </dd>
            <dt className="text-muted">Voraussichtlich</dt>
            <dd className="tabular text-right">
              {number(forecast.projected_consumption)} {meter.unit}
            </dd>
            {forecast.projected_cost !== null && (
              <>
                <dt className="text-muted">Kosten</dt>
                <dd className="tabular text-right">{formatMoney(forecast.projected_cost)}</dd>
              </>
            )}
            {forecast.paid !== null && (
              <>
                <dt className="text-muted">Abschläge</dt>
                <dd className="tabular text-right">
                  {formatMoney(forecast.paid)} ({formatMoney(forecast.installment_month)}/Monat)
                </dd>
              </>
            )}
          </dl>
          {!forecast.reliable && <p className="mt-2 text-xs text-muted">Weniger als 30 Tage gemessen: grobe Schätzung.</p>}
        </>
      )}
      {forecast.missing.length > 0 && (
        <p className="mt-2 text-xs text-muted">
          Für eine genauere Rechnung fehlt am Vertrag: {forecast.missing.join(", ")}.
        </p>
      )}
      {forecast.notes.map((note) => (
        <p key={note} className="mt-1 text-xs text-muted">
          {note}
        </p>
      ))}
    </section>
  );
}

function Readings({ meter, canWrite }: { meter: MeterItem; canWrite: boolean }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const remove = useMutation({
    mutationFn: (id: string) => del(`/readings/${id}`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["meters"] }),
  });
  if (meter.readings.length === 0) return null;
  return (
    <section>
      <button onClick={() => setOpen(!open)} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
        <ChevronDown className={`h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} />
        {meter.readings.length === 1 ? "1 Zählerstand" : `${meter.readings.length} Zählerstände`}
      </button>
      {open && (
        <ul className="mt-2 divide-y divide-line text-sm">
          {meter.readings.map((r) => (
            <li key={r.id} className="flex items-center gap-3 py-1.5">
              <span className="tabular w-24 text-muted">{formatDate(r.read_on)}</span>
              <span className="tabular flex-1">
                {number(r.value, 3)} {meter.unit}
                {r.new_meter && <span className="ml-2 rounded-full bg-canvas px-2 text-xs text-muted">neuer Zähler</span>}
              </span>
              {canWrite && (
                <button
                  onClick={() => confirm("Zählerstand löschen?") && remove.mutate(r.id)}
                  aria-label="Zählerstand löschen"
                  className="rounded-full p-1 text-muted hover:bg-canvas hover:text-urgent"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <ErrorText error={remove.error} />
    </section>
  );
}
