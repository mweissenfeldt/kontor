import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileSignature, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

import { api, ApiError, post, postForFile, type Session } from "../api";
import { TextArea, TextInput } from "../components/form";
import { Button, ErrorText } from "../components/ui";
import { type Contract, formatDate } from "../types";

interface Draft {
  sender_name: string;
  sender_address: string;
  recipient_name: string;
  recipient_address: string;
  cancel_to: string | null;
  paragraphs: string[];
  filename: string;
  paperless: boolean;
}

/** Status line in the decision box: letter sent, confirmation open or received. */
export function CancellationStatus({ contract, session }: { contract: Contract; session: Session }) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const confirm = useMutation({
    mutationFn: () => post<Contract>(`/contracts/${contract.id}/cancellation/confirm`, {}),
    onSuccess: (saved) => {
      client.setQueryData(["contracts", saved.id], saved);
      client.invalidateQueries({ queryKey: ["contracts"], exact: true });
      client.invalidateQueries({ queryKey: ["history", saved.id] });
      client.invalidateQueries({ queryKey: ["deadlines"] });
    },
  });
  const sent = contract.cancellation_sent_on;
  const confirmed = contract.cancellation_confirmed_on;
  const canWrite = contract.can_edit && contract.status !== "ended";

  return (
    <div className="mt-4 flex flex-col items-start gap-3 border-t border-line pt-4 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1 text-[15px]">
        <p className="text-[13px] text-muted">Kündigung</p>
        {sent ? (
          <p className="mt-1 flex flex-wrap items-center gap-2">
            <span
              className={`rounded-full px-2.5 py-0.5 text-sm font-medium ${confirmed ? "bg-ok/15 text-ink" : "bg-soon/20 text-ink"}`}
            >
              {confirmed ? "bestätigt" : "Bestätigung offen"}
            </span>
            <span className="text-muted">
              verschickt am {formatDate(sent)}
              {contract.cancelled_to && `, zum ${formatDate(contract.cancelled_to)}`}
              {confirmed && `, bestätigt am ${formatDate(confirmed)}`}
            </span>
          </p>
        ) : (
          <p className="mt-1 text-muted">Noch kein Kündigungsschreiben erstellt.</p>
        )}
      </div>
      {canWrite && (
        <div className="flex flex-wrap gap-2">
          {sent && !confirmed && (
            <button
              onClick={() => confirm.mutate()}
              disabled={confirm.isPending}
              className="rounded-full border border-line bg-surface px-3.5 py-1.5 text-sm hover:border-muted/40"
            >
              Bestätigung erhalten
            </button>
          )}
          <button
            onClick={() => setOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-3.5 py-1.5 text-sm hover:border-muted/40"
          >
            <FileSignature className="h-4 w-4" strokeWidth={1.75} />
            {sent ? "Schreiben erneut erstellen" : "Kündigungsschreiben"}
          </button>
        </div>
      )}
      <ErrorText error={confirm.error} />
      {open && <CancellationDialog contract={contract} session={session} onClose={() => setOpen(false)} />}
    </div>
  );
}

function CancellationDialog({ contract, session, onClose }: { contract: Contract; session: Session; onClose: () => void }) {
  const client = useQueryClient();
  const draft = useQuery({
    queryKey: ["cancellation-draft", contract.id],
    queryFn: () => api<Draft>(`/contracts/${contract.id}/cancellation`),
    staleTime: 0,
  });
  const [form, setForm] = useState<Draft | null>(null);
  const [text, setText] = useState("");
  const [markCancelled, setMarkCancelled] = useState(true);
  const [storePaperless, setStorePaperless] = useState(true);
  const [saveSender, setSaveSender] = useState(false);
  const [saveRecipient, setSaveRecipient] = useState(false);
  const isAdmin = session.user.role === "admin";

  useEffect(() => {
    if (draft.data && !form) {
      setForm(draft.data);
      setText(draft.data.paragraphs.join("\n\n"));
    }
  }, [draft.data, form]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const set = (patch: Partial<Draft>) => setForm((f) => (f ? { ...f, ...patch } : f));
  const body = () => ({
    sender_name: form!.sender_name,
    sender_address: form!.sender_address,
    recipient_name: form!.recipient_name,
    recipient_address: form!.recipient_address,
    cancel_to: form!.cancel_to || null,
    paragraphs: text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean),
  });

  const download = useMutation({
    mutationFn: () => postForFile(`/contracts/${contract.id}/cancellation/pdf`, body()),
    onSuccess: (blob) => {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = form!.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    },
  });
  const record = useMutation({
    mutationFn: () =>
      post<Contract>(`/contracts/${contract.id}/cancellation`, {
        ...body(),
        mark_cancelled: markCancelled,
        store_in_paperless: storePaperless && !!form?.paperless,
        save_sender_address: saveSender,
        save_recipient_address: saveRecipient,
      }),
    onSuccess: (saved) => {
      client.setQueryData(["contracts", saved.id], saved);
      client.invalidateQueries({ queryKey: ["contracts"], exact: true });
      client.invalidateQueries({ queryKey: ["documents", saved.id] });
      client.invalidateQueries({ queryKey: ["history", saved.id] });
      client.invalidateQueries({ queryKey: ["deadlines"] });
      onClose();
    },
  });
  const fieldErrors = (record.error ?? download.error) instanceof ApiError ? ((record.error ?? download.error) as ApiError).fields : {};

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink/30 sm:items-center sm:p-6" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Kündigungsschreiben"
        onClick={(e) => e.stopPropagation()}
        className="flex max-h-[92vh] w-full max-w-2xl flex-col rounded-t-[var(--radius-panel)] bg-surface shadow-xl sm:rounded-[var(--radius-panel)]"
      >
        <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
          <div>
            <h2 className="text-[19px] font-semibold tracking-tight">Kündigungsschreiben</h2>
            <p className="text-sm text-muted">{contract.title} – Brief nach DIN 5008, passend für ein Fensterkuvert.</p>
          </div>
          <button onClick={onClose} aria-label="Schließen" className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-ink">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {draft.isPending && <Loader2 className="h-5 w-5 animate-spin text-accent" />}
          <ErrorText error={draft.error} />
          {form && (
            <>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-3">
                  <TextInput label="Absender" value={form.sender_name} onChange={(v) => set({ sender_name: v })} error={fieldErrors.sender_name} />
                  <TextArea label="Absenderanschrift" value={form.sender_address} onChange={(v) => set({ sender_address: v })} error={fieldErrors.sender_address} />
                  {isAdmin && (
                    <Check label="Als Absender des Haushalts speichern" checked={saveSender} onChange={setSaveSender} />
                  )}
                </div>
                <div className="space-y-3">
                  <TextInput label="Empfänger" value={form.recipient_name} onChange={(v) => set({ recipient_name: v })} error={fieldErrors.recipient_name} />
                  <TextArea
                    label="Anschrift (Kündigungsadresse)"
                    value={form.recipient_address}
                    onChange={(v) => set({ recipient_address: v })}
                    error={fieldErrors.recipient_address}
                  />
                  {contract.provider_id && (
                    <Check label="Als Kündigungsadresse beim Anbieter speichern" checked={saveRecipient} onChange={setSaveRecipient} />
                  )}
                </div>
              </div>
              <TextInput
                label="Kündigen zum"
                type="date"
                value={form.cancel_to ?? ""}
                onChange={(v) => set({ cancel_to: v || null })}
                hint={form.cancel_to ? "Vorschlag aus dem berechneten Laufzeitende" : "leer = zum nächstmöglichen Termin"}
              />
              <TextArea
                label="Text"
                value={text}
                onChange={setText}
                hint="Absätze mit einer Leerzeile trennen. Anrede und Grußformel ergänzt Kontor."
              />
              <div className="space-y-2 rounded-[var(--radius-control)] bg-canvas p-4">
                <Check label="Vertrag als gekündigt markieren und Bestätigung nachhalten (Termin in 14 Tagen)" checked={markCancelled} onChange={setMarkCancelled} />
                {form.paperless && <Check label="Kopie des Schreibens in Paperless ablegen" checked={storePaperless} onChange={setStorePaperless} />}
              </div>
            </>
          )}
          <ErrorText error={record.error ?? download.error} />
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-line px-5 py-4">
          <Button disabled={!form || record.isPending} onClick={() => record.mutate()}>
            {record.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
            Kündigung erfassen
          </Button>
          <Button variant="secondary" disabled={!form || download.isPending} onClick={() => download.mutate()}>
            <Download className="h-4 w-4" /> PDF herunterladen
          </Button>
          <span className="text-xs text-muted">Verschicken musst du selbst: Brief, E-Mail oder Kundenportal.</span>
        </div>
      </div>
    </div>
  );
}

function Check({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-start gap-2 text-sm">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 h-4 w-4 accent-[var(--color-accent)]" />
      <span>{label}</span>
    </label>
  );
}
