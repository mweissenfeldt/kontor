import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ExternalLink,
  Loader2,
  RotateCw,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { api, post } from "../api";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import {
  type DocumentItem,
  type Extraction,
  type ExtractionField,
  formatDate,
  formatDateTime,
  formatMoney,
} from "../types";

export const UNSURE = 0.6;
export const PROVIDER_PREFIX = "provider.";
export const isProviderField = (f: ExtractionField) => f.key.startsWith(PROVIDER_PREFIX);

const UNITS: Record<string, string> = {
  days: "Tage",
  weeks: "Wochen",
  months: "Monate",
};
const MONEY_KEYS = new Set(["price_amount"]);
const DATE_KEYS = new Set(["contract_date", "start_date", "payment_due_date"]);

export function show(
  field: ExtractionField,
  value: ExtractionField["value"] | ExtractionField["current"],
) {
  if (value === null || value === undefined || value === "") return "–";
  if (typeof value === "boolean") return value ? "ja" : "nein";
  const text = String(value);
  if (
    MONEY_KEYS.has(field.key) ||
    field.label === "Rate" ||
    field.label === "Restwert"
  ) {
    return formatMoney(text);
  }
  if (DATE_KEYS.has(field.key) || /^\d{4}-\d{2}-\d{2}$/.test(text))
    return formatDate(text);
  if (field.key === "notice_unit") return UNITS[text] ?? text;
  if (field.key === "payment_frequency_months") {
    return (
      {
        "1": "monatlich",
        "3": "vierteljährlich",
        "6": "halbjährlich",
        "12": "jährlich",
      }[text] ?? `alle ${text} Monate`
    );
  }
  if (typeof value === "number") return value.toLocaleString("de-DE");
  return text;
}

export function modelName(model: string) {
  if (model.startsWith("claude:")) return "Claude";
  return model.replace(/^ollama:/, "") + " (Ollama)";
}

export function useLatestExtraction(documentId: string) {
  return useQuery({
    queryKey: ["extraction", documentId],
    queryFn: () =>
      api<Extraction | null>(`/documents/${documentId}/extractions/latest`),
    refetchInterval: (q) => (q.state.data?.status === "running" ? 3000 : false),
  });
}

/** Review mask (SPEC.md): document on the left, fields on the right, confirm per field. */
export function ExtractionReview({
  doc,
  contractId,
  onClose,
}: {
  doc: DocumentItem;
  contractId: string;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const latest = useLatestExtraction(doc.id);
  const extraction = latest.data;

  const start = useMutation({
    mutationFn: () => post<Extraction>(`/documents/${doc.id}/extractions`),
    onSuccess: (data) => client.setQueryData(["extraction", doc.id], data),
  });

  // Start reading the first time the review is opened.
  const [started, setStarted] = useState(false);
  useEffect(() => {
    if (!started && latest.isSuccess && extraction === null) {
      setStarted(true);
      start.mutate();
    }
  }, [started, latest.isSuccess, extraction, start]);

  return (
    <Card
      title={`Abgleich mit „${doc.title ?? "Dokument"}“`}
      description="Kontor liest das Dokument mit einem Sprachmodell und stellt jeden Wert neben deine Angaben. Übernommen wird nur, was du anhakst."
      action={
        <button
          onClick={onClose}
          aria-label="Abgleich schließen"
          className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-ink"
        >
          <X className="h-5 w-5" />
        </button>
      }
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[220px_minmax(0,1fr)]">
        <aside className="space-y-3">
          <div className="aspect-[3/4] overflow-hidden rounded-[var(--radius-control)] border border-line bg-canvas">
            <img
              src={`/api/documents/${doc.id}/thumb`}
              alt=""
              onError={(e) => (e.currentTarget.style.visibility = "hidden")}
              className="h-full w-full object-cover object-top"
            />
          </div>
          {doc.paperless_url && (
            <a
              href={doc.paperless_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline"
            >
              <ExternalLink className="h-4 w-4" /> Ganzes Dokument in Paperless
            </a>
          )}
          {extraction && extraction.status !== "running" && (
            <p className="text-xs text-muted">
              {extraction.model
                ? `Gelesen von ${modelName(extraction.model)}`
                : "Lesen fehlgeschlagen"}
              <br />
              {formatDateTime(extraction.created_at)}
            </p>
          )}
          {extraction && extraction.status !== "running" && (
            <button
              onClick={() => start.mutate()}
              disabled={start.isPending}
              className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
            >
              <RotateCw className="h-4 w-4" /> Neu lesen
            </button>
          )}
        </aside>

        <div className="min-w-0">
          <ErrorText error={start.error ?? latest.error} />
          {(latest.isPending ||
            extraction?.status === "running" ||
            (extraction === null && start.isPending)) && (
            <div className="flex items-start gap-3 rounded-[var(--radius-control)] bg-canvas p-4 text-sm">
              <Loader2 className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-accent" />
              <p>
                Das Sprachmodell liest das Dokument.
                <span className="block text-muted">
                  Auf dem eigenen Server dauert das ein bis drei Minuten. Du
                  kannst die Seite offen lassen oder später wiederkommen.
                </span>
              </p>
            </div>
          )}
          {extraction?.status === "failed" && (
            <div className="flex items-start gap-3 rounded-[var(--radius-control)] bg-urgent/10 p-4 text-sm">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-urgent" />
              <div>
                <p className="font-medium">
                  Das Dokument konnte nicht gelesen werden.
                </p>
                <p className="text-muted">{extraction.error}</p>
                <Button
                  variant="secondary"
                  className="mt-3"
                  onClick={() => start.mutate()}
                >
                  Erneut versuchen
                </Button>
              </div>
            </div>
          )}
          {extraction?.status === "done" && (
            <FieldList
              extraction={extraction}
              contractId={contractId}
              documentId={doc.id}
            />
          )}
        </div>
      </div>
    </Card>
  );
}

export function preselected(f: ExtractionField) {
  return f.status === "new" && f.verified && f.confidence >= UNSURE;
}

function FieldList({
  extraction,
  contractId,
  documentId,
}: {
  extraction: Extraction;
  contractId: string;
  documentId: string;
}) {
  const client = useQueryClient();
  const [quote, setQuote] = useState<string | null>(null);
  const groups = useMemo(() => {
    const by = (s: ExtractionField["status"]) =>
      extraction.fields.filter((f) => f.status === s);
    const contract = (fs: ExtractionField[]) => fs.filter((f) => !isProviderField(f));
    return {
      differs: contract(by("differs")),
      added: contract(by("new")),
      provider: extraction.fields.filter(
        (f) => isProviderField(f) && (f.status === "differs" || f.status === "new"),
      ),
      same: by("same"),
      missing: [...by("empty"), ...by("only_kontor")],
    };
  }, [extraction]);

  const [chosen, setChosen] = useState<Set<string>>(
    () => new Set(extraction.fields.filter(preselected).map((f) => f.key)),
  );
  const today = new Date().toISOString().slice(0, 10);
  const [validFrom, setValidFrom] = useState(today);
  const [showSame, setShowSame] = useState(false);

  const apply = useMutation({
    mutationFn: () =>
      post<{ changed: string[]; extraction: Extraction }>(
        `/extractions/${extraction.id}/apply`,
        {
          keys: [...chosen],
          price_valid_from: chosen.has("price_amount") ? validFrom : null,
        },
      ),
    onSuccess: (data) => {
      client.setQueryData(["extraction", documentId], data.extraction);
      client.invalidateQueries({ queryKey: ["contracts"] });
      client.invalidateQueries({ queryKey: ["history", contractId] });
      setChosen(new Set());
    },
  });

  const toggle = (key: string) =>
    setChosen((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const open = groups.differs.length + groups.added.length + groups.provider.length;

  return (
    <div className="space-y-6">
      {quote && <SourceText documentId={documentId} quote={quote} onClose={() => setQuote(null)} />}
      {apply.isSuccess && (
        <p className="flex items-center gap-2 rounded-[var(--radius-control)] bg-ok/10 p-3 text-sm">
          <Check className="h-4 w-4 text-ok" />
          {apply.data.changed.length === 1
            ? "1 Feld übernommen"
            : `${apply.data.changed.length} Felder übernommen`}
          . Die Änderungen stehen im Verlauf
          {apply.data.changed.some((k) => k.startsWith(PROVIDER_PREFIX)) &&
            ", Anbieterdaten unter Stammdaten → Anbieter"}
          .
        </p>
      )}
      {open === 0 && !apply.isSuccess && (
        <p className="rounded-[var(--radius-control)] bg-canvas p-3 text-sm">
          Keine Abweichungen: Alles, was das Modell gefunden hat, stimmt mit
          Kontor überein.
        </p>
      )}

      {groups.differs.length > 0 && (
        <Group
          title="Weicht ab"
          hint="Kontor und Dokument nennen verschiedene Werte. Prüfe, welcher aktuell ist; ein Vertrag von früher kann veraltet sein."
        >
          {groups.differs.map((f) => (
            <Row
              key={f.key}
              field={f}
              checked={chosen.has(f.key)}
              onToggle={() => toggle(f.key)}
              onShowSource={setQuote}
            />
          ))}
        </Group>
      )}
      {groups.added.length > 0 && (
        <Group
          title="Neu aus dem Dokument"
          hint="In Kontor noch leer. Sichere Funde sind vorausgewählt."
        >
          {groups.added.map((f) => (
            <Row
              key={f.key}
              field={f}
              checked={chosen.has(f.key)}
              onToggle={() => toggle(f.key)}
              onShowSource={setQuote}
            />
          ))}
        </Group>
      )}

      {groups.provider.length > 0 && (
        <Group
          title="Anbieter-Stammdaten"
          hint="Gilt für alle Verträge dieses Anbieters. Abweichungen sind nie vorausgewählt; die IBAN prüfst du immer selbst, weil im Vertrag oft dein eigenes Konto steht."
        >
          {groups.provider.map((f) => (
            <Row
              key={f.key}
              field={f}
              checked={chosen.has(f.key)}
              onToggle={() => toggle(f.key)}
              onShowSource={setQuote}
            />
          ))}
        </Group>
      )}

      {chosen.has("price_amount") && (
        <label className="flex flex-wrap items-center gap-3 text-sm">
          <span>Neuer Preis gilt ab</span>
          <input
            type="date"
            value={validFrom}
            onChange={(e) => setValidFrom(e.target.value)}
            className="rounded-[var(--radius-control)] border border-line bg-surface px-3 py-1.5 outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
          />
          <span className="text-muted">
            Der bisherige Preis bleibt im Preisverlauf.
          </span>
        </label>
      )}

      {open > 0 && (
        <div className="flex flex-wrap items-center gap-3">
          <Button
            disabled={chosen.size === 0 || apply.isPending}
            onClick={() => apply.mutate()}
          >
            {apply.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
            {chosen.size === 1
              ? "1 Feld übernehmen"
              : `${chosen.size} Felder übernehmen`}
          </Button>
          <ErrorText error={apply.error} />
        </div>
      )}

      {groups.same.length > 0 && (
        <div>
          <button
            onClick={() => setShowSame(!showSame)}
            className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"
          >
            <ChevronDown
              className={`h-4 w-4 transition-transform ${showSame ? "rotate-180" : ""}`}
            />
            {groups.same.length} Werte stimmen überein
          </button>
          {showSame && (
            <ul className="mt-2 divide-y divide-line text-sm">
              {groups.same.map((f) => (
                <li key={f.key} className="flex justify-between gap-4 py-2">
                  <span className="text-muted">{f.label}</span>
                  <span className="text-right">{show(f, f.value)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {groups.missing.length > 0 && (
        <p className="text-xs text-muted">
          Nicht im Dokument gefunden:{" "}
          {groups.missing.map((f) => f.label).join(", ")}.
        </p>
      )}
    </div>
  );
}

export function Group({
  title,
  hint,
  children,
}: {
  title: string;
  hint: string;
  children: React.ReactNode;
}) {
  return (
    <section>
      <h3 className="text-sm font-semibold">{title}</h3>
      <p className="mb-2 text-xs text-muted">{hint}</p>
      <ul className="divide-y divide-line rounded-[var(--radius-control)] border border-line">
        {children}
      </ul>
    </section>
  );
}

export function Row({
  field,
  checked,
  onToggle,
  onShowSource,
  withCurrent = true,
}: {
  field: ExtractionField;
  checked: boolean;
  onToggle: () => void;
  onShowSource?: (quote: string) => void;
  withCurrent?: boolean;
}) {
  const unsure = field.confidence < UNSURE;
  return (
    <li>
      <label className="grid cursor-pointer grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-2 p-3 hover:bg-canvas">
        <input
          type="checkbox"
          checked={checked}
          onChange={onToggle}
          className="mt-1 h-4 w-4 accent-[var(--color-accent)]"
        />
        <span className="flex items-center gap-2 text-sm font-medium">
          {field.label}
          {unsure && (
            <span
              className="rounded-full bg-soon/15 px-2 text-[11px] font-medium"
              title={`Konfidenz ${Math.round(field.confidence * 100)} %`}
            >
              unsicher
            </span>
          )}
        </span>
        <span className={`col-start-2 grid gap-4 text-sm ${withCurrent ? "grid-cols-2" : ""}`}>
        {withCurrent && (
          <span>
            <span className="block text-xs text-muted">In Kontor</span>
            {show(field, field.current)}
          </span>
        )}
        <span>
          <span className="block text-xs text-muted">Im Dokument</span>
          <span className="font-medium">{show(field, field.value)}</span>
          {field.source_text && (
            <span className="mt-1 block text-xs text-muted">
              „{field.source_text}“
              {!field.verified && " · Stelle nicht im Text gefunden"}
              {field.verified && onShowSource && (
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    onShowSource(field.source_text!);
                  }}
                  className="ml-1 font-medium text-accent-ink hover:underline"
                >
                  im Text zeigen
                </button>
              )}
            </span>
          )}
          {field.note && (
            <span className="mt-1 flex items-center gap-1 text-xs font-medium text-ink">
              <AlertTriangle className="h-3.5 w-3.5 text-soon" />
              {field.note}
            </span>
          )}
        </span>
        </span>
      </label>
    </li>
  );
}

export function ExtractionBadge({ documentId }: { documentId: string }) {
  const latest = useLatestExtraction(documentId);
  const e = latest.data;
  if (!e) return null;
  if (e.status === "running")
    return (
      <span className="inline-flex items-center gap-1 text-xs text-muted">
        <Loader2 className="h-3 w-3 animate-spin" /> wird gelesen
      </span>
    );
  if (e.status === "failed")
    return <span className="text-xs text-urgent">Lesen fehlgeschlagen</span>;
  const open = e.fields.filter((f) => f.status === "differs").length;
  return (
    <span
      className={`inline-flex items-center gap-1 text-xs ${open ? "text-ink" : "text-muted"}`}
    >
      <Sparkles className="h-3 w-3" />
      {open ? `${open} Abweichung${open === 1 ? "" : "en"}` : "abgeglichen"}
    </span>
  );
}

function findQuote(text: string, quote: string): [number, number] | null {
  // OCR text and quote differ in whitespace; match on a whitespace-tolerant pattern.
  const words = quote.trim().split(/\s+/).slice(0, 12).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (words.length === 0) return null;
  const match = new RegExp(words.join("\\s+"), "i").exec(text);
  return match ? [match.index, match.index + match[0].length] : null;
}

/** Recognised text of the document with the quoted passage marked. */
export function SourceText({ documentId, quote, onClose }: { documentId: string; quote: string; onClose: () => void }) {
  const text = useQuery({
    queryKey: ["document-text", documentId],
    queryFn: () => api<{ text: string }>(`/documents/${documentId}/text`),
    staleTime: Infinity,
  });
  const mark = useRef<HTMLElement>(null);
  const range = text.data ? findQuote(text.data.text, quote) : null;
  useEffect(() => {
    mark.current?.scrollIntoView({ block: "center" });
  }, [range?.[0], text.data]);
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/30 p-0 sm:items-center sm:p-6" onClick={onClose}>
      <div
        role="dialog"
        aria-label="Fundstelle im Dokument"
        className="flex max-h-[85vh] w-full max-w-3xl flex-col rounded-t-[var(--radius-panel)] bg-surface shadow-xl sm:rounded-[var(--radius-panel)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-line px-5 py-3">
          <h2 className="text-[15px] font-semibold">Fundstelle im Dokument</h2>
          <button onClick={onClose} aria-label="Schließen" className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-ink">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="overflow-y-auto px-5 py-4">
          {text.isPending && <Loader2 className="h-5 w-5 animate-spin text-accent" />}
          <ErrorText error={text.error} />
          {text.data && (
            <pre className="font-sans text-[13px] leading-relaxed whitespace-pre-wrap text-ink">
              {range ? (
                <>
                  {text.data.text.slice(0, range[0])}
                  <mark ref={mark} className="rounded bg-soon/30 px-0.5 text-ink">
                    {text.data.text.slice(range[0], range[1])}
                  </mark>
                  {text.data.text.slice(range[1])}
                </>
              ) : (
                text.data.text
              )}
            </pre>
          )}
          {text.data && !range && <p className="mt-2 text-xs text-muted">Die Stelle wurde im Text nicht wörtlich gefunden.</p>}
        </div>
      </div>
    </div>
  );
}
