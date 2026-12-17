import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Inbox, Link2, Loader2, RotateCw, ScanSearch, Search, Tag, Trash2, Upload } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { api, del, post, type Session, upload } from "../api";
import { Select, TextInput } from "../components/form";
import { Card, PageTitle } from "../components/Layout";
import { Button, EmptyState, ErrorText } from "../components/ui";
import { useContractTypes, useIntegrationStatus, usePersons } from "../queries";
import type { Extraction, ExtractionField, IntakeDocument, IntakeOverview } from "../types";
import { NewContractTypeInline } from "./ContractTypesPanel";
import { ScanCard } from "./ScanFlow";
import {
  Group,
  isProviderField,
  modelName,
  preselected,
  Row,
  SourceText,
  useLatestExtraction,
} from "./ExtractionReview";

export const useIntake = (enabled = true) =>
  useQuery({
    queryKey: ["intake"],
    enabled,
    queryFn: () => api<IntakeOverview>("/intake"),
    staleTime: 60_000,
    refetchInterval: (q) => (q.state.data?.documents.some((d) => d.pending) ? 5000 : false),
  });

const STATUS_TEXT: Record<string, string> = {
  running: "wird gelesen",
  done: "gelesen",
  failed: "Lesen fehlgeschlagen",
};

/** New contracts from documents: intake on the left, review on the right. */
export function IntakePage({ session }: { session: Session }) {
  const intake = useIntake();
  const status = useIntegrationStatus();
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get("dokument");
  const refresh = () => client.invalidateQueries({ queryKey: ["intake"] });

  const documents = intake.data?.documents ?? [];
  const selected = documents.find((d) => d.id === selectedId) ?? null;
  const select = (id: string | null) => {
    setParams(id ? { dokument: id } : {}, { replace: true });
    if (id) window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const link = useMutation({
    mutationFn: (paperlessId: number) => post<IntakeDocument>("/intake/link", { paperless_id: paperlessId }),
    onSuccess: (doc) => {
      refresh();
      select(doc.id);
    },
  });

  if (status.data && (!status.data.paperless || status.data.models.length === 0)) {
    return (
      <>
        <PageTitle>Vertrag aus Dokument anlegen</PageTitle>
        <EmptyState icon={FileText} title="Noch nicht eingerichtet">
          Dafür braucht Kontor eine Verbindung zu Paperless und ein Sprachmodell. Beides wird auf dem Server eingestellt.
        </EmptyState>
      </>
    );
  }

  return (
    <>
      <PageTitle description="Mit der Kamera scannen, PDF hochladen oder aus Paperless wählen. Kontor liest die Angaben, du prüfst sie und legst den Vertrag an.">
        Vertrag aus Dokument anlegen
      </PageTitle>
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <div className="space-y-6">
          <Card title="Eingang" description="Dokumente, aus denen noch kein Vertrag angelegt ist.">
            {intake.isPending ? (
              <Loader2 className="h-5 w-5 animate-spin text-accent" />
            ) : documents.length === 0 ? (
              <p className="text-sm text-muted">Noch nichts im Eingang. Lade unten ein Dokument hoch oder übernimm eines aus Paperless.</p>
            ) : (
              <ul className="divide-y divide-line">
                {documents.map((d) => (
                  <li key={d.id}>
                    <button
                      onClick={() => select(d.id)}
                      className={`flex w-full items-center gap-3 rounded-[var(--radius-control)] px-2 py-2.5 text-left hover:bg-canvas ${
                        d.id === selectedId ? "bg-accent-soft" : ""
                      }`}
                    >
                      {d.pending ? (
                        <Loader2 className="h-4 w-4 shrink-0 animate-spin text-muted" />
                      ) : (
                        <FileText className="h-4 w-4 shrink-0 text-accent" strokeWidth={1.75} />
                      )}
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium">{d.title ?? "Dokument"}</span>
                        <span className="block text-xs text-muted">
                          {d.pending ? "Paperless verarbeitet …" : d.extraction_status ? STATUS_TEXT[d.extraction_status] : "noch nicht gelesen"}
                        </span>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <ErrorText error={intake.error} />
          </Card>

          {(intake.data?.tagged.length ?? 0) > 0 && (
            <Card
              title="In Paperless markiert"
              description={`Dokumente mit dem Tag „${intake.data!.tag}“, die noch nicht in Kontor sind.`}
            >
              <ul className="divide-y divide-line">
                {intake.data!.tagged.map((t) => (
                  <li key={t.paperless_id} className="flex items-center gap-3 py-2">
                    <Tag className="h-4 w-4 shrink-0 text-muted" strokeWidth={1.75} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm">{t.title}</span>
                      {t.created && <span className="block text-xs text-muted">{new Date(t.created).toLocaleDateString("de-DE")}</span>}
                    </span>
                    <button
                      onClick={() => link.mutate(t.paperless_id)}
                      disabled={link.isPending}
                      className="inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline"
                    >
                      <Inbox className="h-4 w-4" /> In den Eingang
                    </button>
                  </li>
                ))}
              </ul>
              <ErrorText error={link.error} />
            </Card>
          )}

          <ScanCard onFinished={(id) => { refresh(); select(id); }} />
          <UploadCard onDone={(doc) => { refresh(); select(doc.id); }} />
          <PaperlessPick onPick={(id) => link.mutate(id)} busy={link.isPending} />
          {intake.data?.tag_error && <p className="text-xs text-muted">Markierte Dokumente konnten nicht geladen werden: {intake.data.tag_error}</p>}
        </div>

        <div className={selected ? "order-first xl:order-none" : ""}>
          {selected ? (
            <IntakeReview key={selected.id} isAdmin={session.user.role === "admin"} doc={selected} canUseCloud={status.data?.models.some((m) => m.startsWith("claude:")) ?? false} onRemoved={() => { select(null); refresh(); }} />
          ) : (
            <EmptyState icon={ScanSearch} title="Dokument wählen">
              Wähle links ein Dokument aus dem Eingang. Kontor liest es und schlägt die Angaben für den neuen Vertrag vor.
            </EmptyState>
          )}
        </div>
      </div>
    </>
  );
}

function UploadCard({ onDone }: { onDone: (doc: IntakeDocument) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const send = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return upload<IntakeDocument>("/intake/upload", form);
    },
    onSuccess: onDone,
  });
  const pick = (list: FileList | null) => list && list.length > 0 && send.mutate(list[0]);
  return (
    <Card title="Hochladen" description="PDF oder Foto. Kontor legt es mit Tag „Vertrag“ in Paperless ab.">
      <button
        type="button"
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files);
        }}
        className={`flex w-full flex-col items-center gap-2 rounded-[var(--radius-control)] border-2 border-dashed px-4 py-7 text-sm transition-colors ${
          dragging ? "border-accent bg-accent-soft" : "border-line hover:border-accent/50"
        }`}
      >
        {send.isPending ? <Loader2 className="h-6 w-6 animate-spin text-accent" /> : <Upload className="h-6 w-6 text-accent" strokeWidth={1.75} />}
        <span className="font-medium">{send.isPending ? "Wird hochgeladen …" : "Datei wählen oder hierher ziehen"}</span>
        <span className="text-xs text-muted">bis 30 MB</span>
      </button>
      <input
        ref={input}
        type="file"
        accept="application/pdf,image/*"
        className="hidden"
        onChange={(e) => {
          pick(e.target.files);
          e.target.value = "";
        }}
      />
      <div className="mt-3">
        <ErrorText error={send.error} />
      </div>
    </Card>
  );
}

interface SearchHit {
  paperless_id: number;
  title: string;
  created: string | null;
  linked: boolean;
}

function PaperlessPick({ onPick, busy }: { onPick: (id: number) => void; busy: boolean }) {
  const [query, setQuery] = useState("");
  const search = useMutation({
    mutationFn: (q: string) => api<SearchHit[]>(`/paperless/search?q=${encodeURIComponent(q)}`),
  });
  return (
    <Card title="Aus Paperless wählen" description="Dokumente, die schon in Paperless liegen.">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          search.mutate(query);
        }}
        className="relative mb-3"
      >
        <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted" strokeWidth={1.75} />
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="In Paperless suchen"
          aria-label="In Paperless suchen"
          className="w-full rounded-full border border-line bg-surface py-2 pr-4 pl-9 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
        />
      </form>
      <ErrorText error={search.error} />
      <ul className="divide-y divide-line">
        {(search.data ?? []).map((hit) => (
          <li key={hit.paperless_id} className="flex items-center gap-3 py-2">
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm">{hit.title}</span>
              {hit.created && <span className="block text-xs text-muted">{new Date(hit.created).toLocaleDateString("de-DE")}</span>}
            </span>
            {hit.linked ? (
              <span className="text-xs text-muted">schon in Kontor</span>
            ) : (
              <button onClick={() => onPick(hit.paperless_id)} disabled={busy} className="inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline">
                <Link2 className="h-4 w-4" /> Übernehmen
              </button>
            )}
          </li>
        ))}
        {search.isSuccess && search.data.length === 0 && <li className="py-2 text-sm text-muted">Nichts gefunden.</li>}
      </ul>
    </Card>
  );
}

function IntakeReview({
  doc,
  canUseCloud,
  onRemoved,
  isAdmin,
}: {
  doc: IntakeDocument;
  canUseCloud: boolean;
  onRemoved: () => void;
  isAdmin: boolean;
}) {
  const client = useQueryClient();
  const latest = useLatestExtraction(doc.id);
  const extraction = latest.data;
  const [allowCloud, setAllowCloud] = useState(true);

  const start = useMutation({
    mutationFn: (contractTypeId?: string) =>
      post<Extraction>(`/documents/${doc.id}/extractions`, {
        contract_type_id: contractTypeId ?? null,
        allow_cloud: allowCloud,
      }),
    onSuccess: (data) => {
      client.setQueryData(["extraction", doc.id], data);
      client.invalidateQueries({ queryKey: ["intake"] });
    },
  });
  const remove = useMutation({ mutationFn: () => del(`/intake/${doc.id}`), onSuccess: onRemoved });

  // Read right away when only the own model is available; with Claude, ask first.
  const [started, setStarted] = useState(false);
  useEffect(() => {
    if (!started && !canUseCloud && !doc.pending && latest.isSuccess && extraction === null) {
      setStarted(true);
      start.mutate(undefined);
    }
  }, [started, canUseCloud, doc.pending, latest.isSuccess, extraction, start]);

  return (
    <Card
      title={doc.title ?? "Dokument"}
      description={extraction?.model ? `Gelesen von ${modelName(extraction.model)}` : "Neuer Vertrag aus diesem Dokument"}
      action={
        <span className="flex items-center gap-3">
          {extraction && extraction.status !== "running" && (
            <button onClick={() => start.mutate(undefined)} disabled={start.isPending} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
              <RotateCw className="h-4 w-4" /> Neu lesen
            </button>
          )}
          <button onClick={() => remove.mutate()} className="inline-flex items-center gap-1 text-sm text-muted hover:text-urgent" title="Aus dem Eingang nehmen; in Paperless bleibt es">
            <Trash2 className="h-4 w-4" /> Entfernen
          </button>
        </span>
      }
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[180px_minmax(0,1fr)]">
        <aside>
          <div className="aspect-[3/4] overflow-hidden rounded-[var(--radius-control)] border border-line bg-canvas">
            {!doc.pending && (
              <img
                src={`/api/documents/${doc.id}/thumb`}
                alt=""
                onError={(e) => (e.currentTarget.style.visibility = "hidden")}
                className="h-full w-full object-cover object-top"
              />
            )}
          </div>
        </aside>
        <div className="min-w-0 space-y-4">
          <ErrorText error={start.error ?? latest.error ?? remove.error} />
          {doc.pending && <p className="text-sm text-muted">Paperless verarbeitet das Dokument noch. Danach kann Kontor es lesen.</p>}

          {!doc.pending && extraction === null && !start.isPending && (canUseCloud || started) && (
            <div className="space-y-3 rounded-[var(--radius-control)] bg-canvas p-4 text-sm">
              <p>Kontor liest das Dokument und schlägt die Angaben vor.</p>
              {canUseCloud && (
                <label className="flex items-start gap-2">
                  <input type="checkbox" checked={allowCloud} onChange={(e) => setAllowCloud(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[var(--color-accent)]" />
                  <span>
                    Claude-API als Ausweich erlauben
                    <span className="block text-xs text-muted">Nur wenn das Modell auf dem eigenen Server scheitert oder unsicher ist; der Text verlässt dann den Server.</span>
                  </span>
                </label>
              )}
              <Button onClick={() => start.mutate(undefined)}>Dokument lesen</Button>
            </div>
          )}

          {(extraction?.status === "running" || start.isPending) && (
            <div className="flex items-start gap-3 rounded-[var(--radius-control)] bg-canvas p-4 text-sm">
              <Loader2 className="mt-0.5 h-5 w-5 shrink-0 animate-spin text-accent" />
              <p>
                Das Sprachmodell liest das Dokument und bestimmt die Vertragsart.
                <span className="block text-muted">Auf dem eigenen Server dauert das zwei bis vier Minuten.</span>
              </p>
            </div>
          )}

          {extraction?.status === "failed" && (
            <div className="rounded-[var(--radius-control)] bg-urgent/10 p-4 text-sm">
              <p className="font-medium">Das Dokument konnte nicht gelesen werden.</p>
              <p className="text-muted">{extraction.error}</p>
              <Button variant="secondary" className="mt-3" onClick={() => start.mutate(undefined)}>
                Erneut versuchen
              </Button>
            </div>
          )}

          {extraction?.status === "done" && (
            <CreateForm isAdmin={isAdmin} doc={doc} extraction={extraction} onReread={(typeId) => start.mutate(typeId)} rereading={start.isPending} />
          )}
        </div>
      </div>
    </Card>
  );
}

function CreateForm({
  doc,
  extraction,
  onReread,
  rereading,
  isAdmin,
}: {
  isAdmin: boolean;
  doc: IntakeDocument;
  extraction: Extraction;
  onReread: (contractTypeId: string) => void;
  rereading: boolean;
}) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const types = useContractTypes();
  const persons = usePersons();

  const byKey = useMemo(() => Object.fromEntries(extraction.fields.map((f) => [f.key, f])), [extraction]);
  const suggestedType = (types.data ?? []).find((t) => t.name === byKey.contract_type?.value);
  const suggestedHolder = (persons.data ?? []).find((p) => p.name === extraction.holder_name);
  const provider = byKey.provider_name?.value ? String(byKey.provider_name.value) : null;

  const [typeId, setTypeId] = useState<string | null>(null);
  const [holderId, setHolderId] = useState<string | null>(null);
  const [title, setTitle] = useState<string | null>(null);
  const effectiveType = typeId ?? suggestedType?.id ?? null;
  const effectiveHolder = holderId ?? suggestedHolder?.id ?? null;
  const typeName = (types.data ?? []).find((t) => t.id === effectiveType)?.name ?? null;
  const effectiveTitle = title ?? ([provider, typeName].filter(Boolean).join(" – ") || "Neuer Vertrag");

  const fields = extraction.fields.filter((f) => f.key !== "contract_type" && f.value !== null);
  const missing = extraction.fields.filter((f) => f.key !== "contract_type" && f.value === null);
  const [chosen, setChosen] = useState<Set<string>>(() => new Set(fields.filter(preselected).map((f) => f.key)));
  const [validFrom, setValidFrom] = useState<string>(() => String(byKey.start_date?.value ?? new Date().toISOString().slice(0, 10)));
  const [quote, setQuote] = useState<string | null>(null);
  const toggle = (key: string) =>
    setChosen((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  const typeChanged = effectiveType !== null && effectiveType !== suggestedType?.id;
  const create = useMutation({
    mutationFn: () =>
      post<{ contract_id: string }>(`/intake/${doc.id}/contract`, {
        extraction_id: extraction.id,
        title: effectiveTitle,
        contract_type_id: effectiveType,
        holder_person_id: effectiveHolder,
        keys: [...chosen].filter((k) => !(typeChanged && k.startsWith("custom_fields."))),
        price_valid_from: chosen.has("price_amount") ? validFrom : null,
      }),
    onSuccess: ({ contract_id }) => {
      client.invalidateQueries({ queryKey: ["intake"] });
      client.invalidateQueries({ queryKey: ["contracts"] });
      navigate(`/vertraege/${contract_id}`);
    },
  });

  return (
    <div className="space-y-5">
      {quote && <SourceText documentId={doc.id} quote={quote} onClose={() => setQuote(null)} />}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput label="Titel" value={effectiveTitle} onChange={setTitle} className="sm:col-span-2" />
        <div>
          <Select
            label="Vertragsart"
            value={effectiveType}
            onChange={setTypeId}
            empty="Ohne Vertragsart"
            options={(types.data ?? []).map((t) => ({ value: t.id, label: t.name }))}
          />
          <p className="mt-1 text-xs text-muted">
            {suggestedType ? `Vorschlag des Modells: ${suggestedType.name}` : "Das Modell hat keine passende Vertragsart erkannt."}
          </p>
          <NewContractTypeInline isAdmin={isAdmin} onCreated={(t) => setTypeId(t.id)} />
          {typeChanged && (
            <button onClick={() => onReread(effectiveType!)} disabled={rereading} className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-accent-ink hover:underline">
              <ScanSearch className="h-3.5 w-3.5" /> Zusatzfelder für diese Art lesen
            </button>
          )}
        </div>
        <div>
          <Select
            label="Vertragsnehmer"
            value={effectiveHolder}
            onChange={setHolderId}
            empty="Niemand ausgewählt"
            options={(persons.data ?? []).map((p) => ({ value: p.id, label: p.name }))}
          />
          {suggestedHolder && <p className="mt-1 text-xs text-muted">Name im Dokument gefunden</p>}
        </div>
      </div>

      {fields.length > 0 ? (
        <Group title="Aus dem Dokument" hint="Sichere, belegte Werte sind vorausgewählt. Nur angehakte Felder kommen in den Vertrag.">
          {fields.filter((f) => !isProviderField(f)).map((f: ExtractionField) => (
            <Row
              key={f.key}
              field={f}
              checked={chosen.has(f.key)}
              onToggle={() => toggle(f.key)}
              onShowSource={setQuote}
              withCurrent={false}
            />
          ))}
        </Group>
      ) : (
        <p className="text-sm text-muted">Das Modell hat keine Angaben gefunden. Du kannst den Vertrag trotzdem anlegen und die Angaben selbst eintragen.</p>
      )}
      {fields.some(isProviderField) && (
        <Group
          title="Anbieter-Stammdaten"
          hint={
            chosen.has("provider_name")
              ? "Ergänzt beim Anbieter nur Angaben, die dort noch fehlen. Die IBAN prüfst du selbst: Im Vertrag steht oft dein eigenes Konto."
              : "Wird nur übernommen, wenn oben der Anbieter angehakt ist."
          }
        >
          {fields.filter(isProviderField).map((f: ExtractionField) => (
            <Row
              key={f.key}
              field={f}
              checked={chosen.has(f.key)}
              onToggle={() => toggle(f.key)}
              onShowSource={setQuote}
              withCurrent={false}
            />
          ))}
        </Group>
      )}
      {typeChanged && fields.some((f) => f.key.startsWith("custom_fields.")) && (
        <p className="text-xs text-muted">Die Zusatzfelder gehören zur vorgeschlagenen Art und werden nicht übernommen. Lies sie für die gewählte Art neu.</p>
      )}

      {chosen.has("price_amount") && (
        <label className="flex flex-wrap items-center gap-3 text-sm">
          <span>Betrag gilt ab</span>
          <input
            type="date"
            value={validFrom}
            onChange={(e) => setValidFrom(e.target.value)}
            className="rounded-[var(--radius-control)] border border-line bg-surface px-3 py-1.5 outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft"
          />
        </label>
      )}

      {missing.length > 0 && <p className="text-xs text-muted">Nicht im Dokument gefunden: {missing.map((f) => f.label).join(", ")}.</p>}

      <div className="flex flex-wrap items-center gap-3">
        <Button disabled={create.isPending || !effectiveTitle.trim()} onClick={() => create.mutate()}>
          {create.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
          Vertrag anlegen
        </Button>
        <span className="text-xs text-muted">Laufzeit und Frist, die fehlen, kommen aus der Vertragsart. Alles lässt sich danach am Vertrag ändern.</span>
      </div>
      <ErrorText error={create.error} />
    </div>
  );
}

/** Overview ("Pflege"): documents waiting for a contract. */
export function IntakeHint({ enabled }: { enabled: boolean }) {
  const intake = useIntake(enabled);
  const count = (intake.data?.documents.length ?? 0) + (intake.data?.tagged.length ?? 0);
  if (!enabled || count === 0) return null;
  return (
    <Link
      to="/vertraege/aus-dokument"
      className="mb-3 flex items-center gap-2 rounded-[var(--radius-control)] bg-accent-soft px-3 py-2 text-sm hover:bg-accent-soft/70"
    >
      <Inbox className="h-4 w-4 shrink-0 text-accent" strokeWidth={1.75} />
      <span className="min-w-0 flex-1">
        {count === 1 ? "1 neues Vertragsdokument" : `${count} neue Vertragsdokumente`} warten auf einen Vertrag
      </span>
      <span className="shrink-0 text-xs font-medium text-accent-ink">Anlegen</span>
    </Link>
  );
}
