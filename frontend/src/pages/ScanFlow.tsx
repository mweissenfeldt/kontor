import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowRight, Camera, Check, Crop, Images, Loader2, Maximize, RotateCcw, Trash2, X } from "lucide-react";
import { type ButtonHTMLAttributes, type PointerEvent as ReactPointerEvent, useRef, useState } from "react";

import { api, del, post, put, upload } from "../api";
import { Select } from "../components/form";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { DOCUMENT_ROLE_LABELS, type DocumentRole, type Point, type Scan, type ScanPage } from "../types";

const ROLE_OPTIONS = Object.entries(DOCUMENT_ROLE_LABELS).map(([value, label]) => ({ value, label }));

const imageUrl = (page: ScanPage, variant: "thumb" | "preview" | "result") =>
  `/api/scans/pages/${page.id}/${variant}?v=${page.version}`;

/**
 * Scan a paper document with the phone camera: photos page by page, Kontor crops
 * them, unsure pages get four corners to drag, "Fertig" builds the PDF for Paperless.
 */
export function ScanCard({
  contractId = null,
  onFinished,
}: {
  contractId?: string | null;
  onFinished: (documentId: string) => void;
}) {
  const client = useQueryClient();
  const key = ["scan", contractId ?? "intake"];
  const scan = useQuery({
    queryKey: key,
    queryFn: () => api<Scan | null>(`/scans/open${contractId ? `?contract_id=${contractId}` : ""}`),
  });
  const [role, setRole] = useState<DocumentRole>("contract");
  const [editing, setEditing] = useState<string | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);

  const current = scan.data ?? null;
  const pages = current?.pages ?? [];
  const setScan = (data: Scan | null) => client.setQueryData(key, data);

  const add = useMutation({
    mutationFn: async (files: File[]) => {
      let target = current ?? (await post<Scan>("/scans", { contract_id: contractId, role }));
      setScan(target);
      let firstUnsure: string | null = null;
      setProgress({ done: 0, total: files.length });
      for (const [i, file] of files.entries()) {
        const form = new FormData();
        form.append("file", file);
        const page = await upload<ScanPage>(`/scans/${target.id}/pages`, form);
        target = { ...target, pages: [...target.pages, page] };
        setScan(target);
        setProgress({ done: i + 1, total: files.length });
        if (page.needs_review && !firstUnsure) firstUnsure = page.id;
      }
      return firstUnsure;
    },
    onSuccess: (firstUnsure) => firstUnsure && setEditing(firstUnsure),
    onSettled: () => setProgress(null),
  });

  const updatePage = (page: ScanPage) =>
    setScan(current && { ...current, pages: current.pages.map((p) => (p.id === page.id ? page : p)) });

  const toggle = useMutation({
    mutationFn: (page: ScanPage) => put<ScanPage>(`/scans/pages/${page.id}`, { enhanced: !page.enhanced }),
    onSuccess: updatePage,
  });
  const remove = useMutation({
    mutationFn: (page: ScanPage) => del(`/scans/pages/${page.id}`),
    onSuccess: () => scan.refetch(),
  });
  const move = useMutation({
    mutationFn: ({ index, by }: { index: number; by: number }) => {
      const ids = pages.map((p) => p.id);
      [ids[index], ids[index + by]] = [ids[index + by], ids[index]];
      return put<Scan>(`/scans/${current!.id}/order`, { page_ids: ids });
    },
    onSuccess: setScan,
  });
  const discard = useMutation({
    mutationFn: () => del(`/scans/${current!.id}`),
    onSuccess: () => setScan(null),
  });
  const finish = useMutation({
    mutationFn: () => post<{ document_id: string }>(`/scans/${current!.id}/finish`),
    onSuccess: ({ document_id }) => {
      setScan(null);
      onFinished(document_id);
    },
  });

  const pick = (list: FileList | null) => list && list.length > 0 && add.mutate([...list]);
  const unsure = pages.filter((p) => p.needs_review);
  const busy = add.isPending || finish.isPending;
  const editPage = pages.find((p) => p.id === editing) ?? null;

  return (
    <Card
      title="Mit der Kamera scannen"
      description="Fotografiere den Vertrag Seite für Seite. Kontor schneidet die Ränder ab, richtet die Seiten gerade und macht daraus eine PDF."
    >
      {contractId && pages.length === 0 && (
        <div className="mb-3">
          <Select label="Art des Dokuments" value={role} onChange={(v) => setRole((v ?? "contract") as DocumentRole)} options={ROLE_OPTIONS} />
        </div>
      )}

      {pages.length > 0 && (
        <ol className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
          {pages.map((page, index) => (
            <li key={page.id} className="rounded-[var(--radius-control)] border border-line p-2">
              <button
                type="button"
                onClick={() => setEditing(page.id)}
                className="relative block aspect-[3/4] w-full overflow-hidden rounded-md bg-canvas"
                aria-label={`Seite ${index + 1} bearbeiten`}
              >
                <img src={imageUrl(page, "thumb")} alt="" className="h-full w-full object-contain" loading="lazy" />
                <span className="absolute top-1 left-1 rounded-full bg-ink/70 px-2 text-xs font-medium text-white">{index + 1}</span>
              </button>
              <p className={`mt-1.5 flex items-center gap-1 text-xs ${page.needs_review ? "font-medium text-soon" : "text-muted"}`}>
                {page.needs_review ? (
                  <>
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" /> Ecken prüfen
                  </>
                ) : page.auto ? (
                  <>
                    <Check className="h-3.5 w-3.5 shrink-0 text-ok" /> automatisch zugeschnitten
                  </>
                ) : page.corners ? (
                  "von Hand zugeschnitten"
                ) : (
                  "ganzes Foto"
                )}
              </p>
              <div className="mt-1 flex items-center justify-between gap-1">
                <span className="flex">
                  <IconButton label="Nach vorn" disabled={index === 0 || move.isPending} onClick={() => move.mutate({ index, by: -1 })}>
                    <ArrowLeft className="h-4 w-4" />
                  </IconButton>
                  <IconButton label="Nach hinten" disabled={index === pages.length - 1 || move.isPending} onClick={() => move.mutate({ index, by: 1 })}>
                    <ArrowRight className="h-4 w-4" />
                  </IconButton>
                </span>
                <span className="flex">
                  <IconButton label="Ecken anpassen" onClick={() => setEditing(page.id)}>
                    <Crop className="h-4 w-4" />
                  </IconButton>
                  <IconButton label="Seite löschen" onClick={() => remove.mutate(page)} danger>
                    <Trash2 className="h-4 w-4" />
                  </IconButton>
                </span>
              </div>
              <div className="mt-1 grid grid-cols-2 rounded-md bg-canvas p-0.5 text-xs" role="group" aria-label={`Darstellung Seite ${index + 1}`}>
                {[false, true].map((value) => (
                  <button
                    key={String(value)}
                    type="button"
                    aria-pressed={page.enhanced === value}
                    disabled={toggle.isPending || page.enhanced === value}
                    onClick={() => toggle.mutate(page)}
                    className={`rounded py-1 ${page.enhanced === value ? "bg-surface font-medium text-ink shadow-sm" : "text-muted hover:text-ink"}`}
                  >
                    {value ? "Verbessert" : "Original"}
                  </button>
                ))}
              </div>
            </li>
          ))}
        </ol>
      )}

      {progress && (
        <p className="mb-3 flex items-center gap-2 text-sm text-muted">
          <Loader2 className="h-4 w-4 animate-spin text-accent" />
          {progress.total > 1 ? `Seite ${progress.done + 1} von ${progress.total} wird zugeschnitten …` : "Seite wird zugeschnitten …"}
        </p>
      )}

      <div className="grid grid-cols-2 gap-2">
        <Button variant={pages.length ? "secondary" : "primary"} disabled={busy} onClick={() => camera.current?.click()}>
          <Camera className="h-4 w-4" /> {pages.length ? "Weitere Seite" : "Foto aufnehmen"}
        </Button>
        <Button variant="secondary" disabled={busy} onClick={() => gallery.current?.click()}>
          <Images className="h-4 w-4" /> Aus Fotos wählen
        </Button>
      </div>
      {/* capture opens the camera directly on phones; on a computer it is a file picker. */}
      <input
        ref={camera}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          pick(e.target.files);
          e.target.value = "";
        }}
      />
      <input
        ref={gallery}
        type="file"
        accept="image/*,.heic,.heif"
        multiple
        className="hidden"
        onChange={(e) => {
          pick(e.target.files);
          e.target.value = "";
        }}
      />

      {pages.length > 0 && (
        <div className="mt-4 space-y-2 border-t border-line pt-4">
          {unsure.length > 0 && (
            <p className="text-sm text-soon">
              {unsure.length === 1 ? "Bei einer Seite" : `Bei ${unsure.length} Seiten`} waren die Ränder nicht sicher zu erkennen. Tippe sie an und
              zieh die Ecken auf das Blatt.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={busy || unsure.length > 0} onClick={() => finish.mutate()}>
              {finish.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              Fertig: PDF erstellen ({pages.length} {pages.length === 1 ? "Seite" : "Seiten"})
            </Button>
            <Button variant="danger" disabled={busy || discard.isPending} onClick={() => discard.mutate()}>
              Verwerfen
            </Button>
          </div>
        </div>
      )}
      <div className="mt-3">
        <ErrorText error={add.error ?? finish.error ?? remove.error ?? move.error ?? toggle.error ?? discard.error ?? scan.error} />
      </div>

      {editPage && (
        <CornerEditor
          key={editPage.id + editPage.version}
          page={editPage}
          number={pages.indexOf(editPage) + 1}
          onSaved={(page) => {
            updatePage(page);
            const next = pages.find((p) => p.needs_review && p.id !== page.id);
            setEditing(next ? next.id : null);
          }}
          onClose={() => setEditing(null)}
        />
      )}
    </Card>
  );
}

function IconButton({
  label,
  danger = false,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; danger?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      {...props}
      className={`grid h-9 w-9 place-items-center rounded-md text-muted disabled:opacity-30 ${danger ? "hover:text-urgent" : "hover:bg-canvas hover:text-ink"}`}
    />
  );
}

/** Photo with four draggable corners; the result is cut out like the automatic crop. */
function CornerEditor({
  page,
  number,
  onSaved,
  onClose,
}: {
  page: ScanPage;
  number: number;
  onSaved: (page: ScanPage) => void;
  onClose: () => void;
}) {
  const [points, setPoints] = useState<Point[]>(page.corners ?? page.detected_corners);
  const [enhanced, setEnhanced] = useState(page.enhanced);
  const [showResult, setShowResult] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const dragging = useRef<number | null>(null);

  const save = useMutation({
    mutationFn: (body: { corners?: Point[]; whole?: boolean; enhanced: boolean }) => put<ScanPage>(`/scans/pages/${page.id}`, body),
    onSuccess: onSaved,
  });

  const moveTo = (e: ReactPointerEvent) => {
    if (dragging.current === null || !frame.current) return;
    const box = frame.current.getBoundingClientRect();
    const x = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width));
    const y = Math.min(1, Math.max(0, (e.clientY - box.top) / box.height));
    const index = dragging.current;
    setPoints((prev) => prev.map((p, i) => (i === index ? [Number(x.toFixed(4)), Number(y.toFixed(4))] : p)));
  };

  const polygon = points.map(([x, y]) => `${x},${y}`).join(" ");
  const unsure = page.needs_review;

  return (
    <div className="fixed inset-0 z-[60] flex flex-col bg-ink text-white" role="dialog" aria-modal="true" aria-label={`Seite ${number} zuschneiden`}>
      <header className="flex items-center justify-between gap-3 px-4 py-3">
        <div className="min-w-0">
          <p className="font-semibold">Seite {number}</p>
          <p className="text-sm text-white/70">
            {showResult
              ? "So kommt die Seite in die PDF."
              : unsure
                ? "Die Ränder waren nicht sicher zu erkennen. Zieh die vier Punkte auf die Ecken des Blatts."
                : "Zieh die Punkte auf die Ecken des Blatts, falls etwas fehlt oder zu viel drauf ist."}
          </p>
        </div>
        <button onClick={onClose} aria-label="Schließen" className="rounded-full p-2 hover:bg-white/10">
          <X className="h-5 w-5" />
        </button>
      </header>

      <div className="flex min-h-0 flex-1 items-center justify-center overflow-hidden px-6 py-3">
        {showResult ? (
          <img src={imageUrl(page, "result")} alt={`Seite ${number}, zugeschnitten`} className="max-h-full max-w-full bg-white object-contain" />
        ) : (
          <div
            ref={frame}
            className="relative inline-block touch-none select-none"
            onPointerMove={moveTo}
            onPointerUp={() => (dragging.current = null)}
            onPointerCancel={() => (dragging.current = null)}
          >
            <img src={imageUrl(page, "preview")} alt={`Foto von Seite ${number}`} draggable={false} className="block max-h-[calc(100dvh-17rem)] max-w-full" />
            <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="pointer-events-none absolute inset-0 h-full w-full">
              <path d={`M0,0 H1 V1 H0 Z M${points.map(([x, y]) => `${x},${y}`).join(" L")} Z`} fill="rgba(0,0,0,0.45)" fillRule="evenodd" />
              <polygon points={polygon} fill="none" stroke="var(--color-accent-soft)" strokeWidth="2" vectorEffect="non-scaling-stroke" />
            </svg>
            {points.map(([x, y], i) => (
              <button
                key={i}
                type="button"
                aria-label={["Ecke oben links", "Ecke oben rechts", "Ecke unten rechts", "Ecke unten links"][i]}
                onPointerDown={(e) => {
                  dragging.current = i;
                  e.currentTarget.setPointerCapture(e.pointerId);
                }}
                onPointerMove={moveTo}
                onPointerUp={() => (dragging.current = null)}
                style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
                className="absolute grid h-11 w-11 -translate-x-1/2 -translate-y-1/2 cursor-grab touch-none place-items-center"
              >
                <span className="h-5 w-5 rounded-full border-2 border-white bg-accent shadow" />
              </button>
            ))}
          </div>
        )}
      </div>

      <footer className="space-y-3 px-4 pt-2 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="flex flex-wrap items-center justify-center gap-2 text-sm">
          <div className="inline-flex rounded-full bg-white/10 p-1" role="group" aria-label="Darstellung">
            {[
              [false, "Original"],
              [true, "Verbessert"],
            ].map(([value, label]) => (
              <button
                key={String(value)}
                type="button"
                onClick={() => setEnhanced(value as boolean)}
                className={`rounded-full px-3 py-1 ${enhanced === value ? "bg-white text-ink" : "text-white/80"}`}
              >
                {label as string}
              </button>
            ))}
          </div>
          {!unsure && (
            <button type="button" onClick={() => setShowResult((v) => !v)} className="rounded-full px-3 py-1.5 text-white/80 hover:bg-white/10">
              {showResult ? "Ecken zeigen" : "Ergebnis zeigen"}
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button
            disabled={save.isPending}
            onClick={() =>
              // Unchanged corners of an automatic crop stay automatic; only the look changes.
              save.mutate(page.corners && JSON.stringify(points) === JSON.stringify(page.corners) ? { enhanced } : { corners: points, enhanced })
            }
          >
            {save.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Crop className="h-4 w-4" />}
            Zuschneiden
          </Button>
          <button
            type="button"
            disabled={save.isPending}
            onClick={() => save.mutate({ whole: true, enhanced })}
            className="inline-flex items-center gap-1.5 rounded-[var(--radius-control)] px-3 py-2.5 text-[15px] text-white/85 hover:bg-white/10"
          >
            <Maximize className="h-4 w-4" /> Ganzes Foto
          </button>
          <button
            type="button"
            onClick={() => setPoints(page.detected_corners)}
            className="inline-flex items-center gap-1.5 rounded-[var(--radius-control)] px-3 py-2.5 text-[15px] text-white/85 hover:bg-white/10"
          >
            <RotateCcw className="h-4 w-4" /> Erkannte Ecken
          </button>
        </div>
        {save.error && <p className="text-center text-sm text-urgent-soft">{save.error.message}</p>}
      </footer>
    </div>
  );
}
