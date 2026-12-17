import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, FileText, Link2, Loader2, ScanSearch, Search, Unlink, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { api, del, post, upload } from "../api";
import { Select } from "../components/form";
import { Card } from "../components/Layout";
import { EmptyState, ErrorText } from "../components/ui";
import { useDocuments, useIntegrationStatus } from "../queries";
import {
  type Contract,
  DOCUMENT_ROLE_LABELS,
  type DocumentItem,
  type DocumentRole,
} from "../types";
import { ExtractionBadge, ExtractionReview } from "./ExtractionReview";
import { ScanCard } from "./ScanFlow";

interface SearchHit {
  paperless_id: number;
  title: string;
  created: string | null;
  linked: boolean;
}

const ROLE_OPTIONS = Object.entries(DOCUMENT_ROLE_LABELS).map(([value, label]) => ({ value, label }));

export function DocumentsTab({ contract }: { contract: Contract }) {
  const status = useIntegrationStatus();
  const documents = useDocuments(contract.id);
  const client = useQueryClient();
  const [reviewing, setReviewing] = useState<DocumentItem | null>(null);
  const canRead = contract.can_edit && (status.data?.models.length ?? 0) > 0;
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["documents", contract.id] });
    client.invalidateQueries({ queryKey: ["history", contract.id] });
  };
  // A finished scan is read as soon as Paperless has processed it.
  const [scanned, setScanned] = useState<string | null>(null);
  useEffect(() => {
    const doc = documents.data?.find((d) => d.id === scanned);
    if (doc && !doc.pending && canRead) {
      setScanned(null);
      setReviewing(doc);
    }
  }, [scanned, documents.data, canRead]);

  if (status.data && !status.data.paperless) {
    return (
      <EmptyState icon={FileText} title="Paperless ist noch nicht angebunden">
        Sobald die Verbindung eingerichtet ist, lädst du hier Verträge hoch oder verknüpfst
        Dokumente, die schon in Paperless liegen.
      </EmptyState>
    );
  }

  return (
    <div className="space-y-6">
      {reviewing && (
        <ExtractionReview doc={reviewing} contractId={contract.id} onClose={() => setReviewing(null)} />
      )}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Card title="Dokumente" description="Die Dateien liegen in Paperless; Kontor zeigt Vorschau und Link.">
        {documents.isPending ? null : (documents.data ?? []).length === 0 ? (
          <p className="text-sm text-muted">Noch keine Dokumente.</p>
        ) : (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {documents.data!.map((d) => (
              <DocumentCard
                key={d.id}
                doc={d}
                canEdit={contract.can_edit}
                onChange={refresh}
                onReview={canRead && !d.pending ? () => setReviewing(d) : undefined}
              />
            ))}
          </ul>
        )}
      </Card>
      {contract.can_edit && (
        <div className="space-y-6">
          <ScanCard
            contractId={contract.id}
            onFinished={(id) => {
              setScanned(id);
              refresh();
            }}
          />
          <UploadCard contractId={contract.id} onDone={refresh} />
          <LinkCard contractId={contract.id} onDone={refresh} />
        </div>
      )}
      </div>
    </div>
  );
}

function DocumentCard({
  doc,
  canEdit,
  onChange,
  onReview,
}: {
  doc: DocumentItem;
  canEdit: boolean;
  onChange: () => void;
  onReview?: () => void;
}) {
  const unlink = useMutation({ mutationFn: () => del(`/documents/${doc.id}`), onSuccess: onChange });
  return (
    <li className="flex gap-3 rounded-[var(--radius-control)] border border-line p-3">
      <div className="grid h-24 w-[72px] shrink-0 place-items-center overflow-hidden rounded-md bg-canvas">
        {doc.pending ? (
          <Loader2 className="h-5 w-5 animate-spin text-muted" />
        ) : (
          <img src={`/api/documents/${doc.id}/thumb`} alt="" className="h-full w-full object-cover object-top" loading="lazy" />
        )}
      </div>
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-sm font-medium">{doc.title ?? "Dokument"}</p>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted">
          {DOCUMENT_ROLE_LABELS[doc.role]}
          {!doc.pending && <ExtractionBadge documentId={doc.id} />}
        </p>
        {doc.pending && (
          <p className={`mt-1 text-xs ${doc.error ? "text-urgent" : "text-muted"}`}>
            {doc.error ?? "Paperless verarbeitet das Dokument …"}
          </p>
        )}
        <div className="mt-2 flex flex-wrap gap-3 text-xs">
          {onReview && (
            <button onClick={onReview} className="inline-flex items-center gap-1 font-medium text-accent-ink hover:underline">
              <ScanSearch className="h-3.5 w-3.5" /> Mit Vertrag abgleichen
            </button>
          )}
          {doc.paperless_url && (
            <a href={doc.paperless_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-accent-ink hover:underline">
              <ExternalLink className="h-3.5 w-3.5" /> In Paperless öffnen
            </a>
          )}
          {canEdit && (
            <button onClick={() => unlink.mutate()} className="inline-flex items-center gap-1 text-muted hover:text-urgent">
              <Unlink className="h-3.5 w-3.5" /> Verknüpfung lösen
            </button>
          )}
        </div>
      </div>
    </li>
  );
}

function UploadCard({ contractId, onDone }: { contractId: string; onDone: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [role, setRole] = useState<DocumentRole>("contract");
  const [dragging, setDragging] = useState(false);
  const send = useMutation({
    mutationFn: async (files: File[]) => {
      for (const file of files) {
        const form = new FormData();
        form.append("file", file);
        form.append("role", role);
        await upload(`/contracts/${contractId}/documents`, form);
      }
    },
    onSuccess: onDone,
  });
  const pick = (list: FileList | null) => list && list.length > 0 && send.mutate([...list]);

  return (
    <Card title="Hochladen" description="PDF oder Foto. Kontor legt es mit Tag „Vertrag“ in Paperless ab.">
      <div className="mb-3">
        <Select label="Art des Dokuments" value={role} onChange={(v) => setRole((v ?? "contract") as DocumentRole)} options={ROLE_OPTIONS} />
      </div>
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
        className={`flex w-full flex-col items-center gap-2 rounded-[var(--radius-control)] border-2 border-dashed px-4 py-8 text-sm transition-colors ${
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
        multiple
        accept="application/pdf,image/*"
        capture={undefined}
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

function LinkCard({ contractId, onDone }: { contractId: string; onDone: () => void }) {
  const [query, setQuery] = useState("");
  const search = useMutation({
    mutationFn: (q: string) => api<SearchHit[]>(`/paperless/search?q=${encodeURIComponent(q)}`),
  });
  const link = useMutation({
    mutationFn: (id: number) => post(`/contracts/${contractId}/documents/link`, { paperless_id: id, role: "contract" }),
    onSuccess: () => {
      onDone();
      if (query) search.mutate(query);
    },
  });
  return (
    <Card title="Aus Paperless verknüpfen" description="Dokumente, die schon in Paperless liegen.">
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
      <ErrorText error={search.error ?? link.error} />
      <ul className="divide-y divide-line">
        {(search.data ?? []).map((hit) => (
          <li key={hit.paperless_id} className="flex items-center gap-3 py-2">
            <span className="min-w-0 flex-1">
              <span className="block truncate text-sm">{hit.title}</span>
              {hit.created && <span className="block text-xs text-muted">{new Date(hit.created).toLocaleDateString("de-DE")}</span>}
            </span>
            {hit.linked ? (
              <span className="text-xs text-muted">verknüpft</span>
            ) : (
              <button onClick={() => link.mutate(hit.paperless_id)} className="inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline">
                <Link2 className="h-4 w-4" /> Verknüpfen
              </button>
            )}
          </li>
        ))}
        {search.isSuccess && search.data.length === 0 && <li className="py-2 text-sm text-muted">Nichts gefunden.</li>}
      </ul>
    </Card>
  );
}
