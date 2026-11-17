import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileDown, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";

import { api, put } from "../api";
import { TextArea } from "../components/form";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";

type Notes = { notes: string };

const EXAMPLE =
  "Zum Beispiel: Wo der Notfallordner steht. Wo das Notfall-Kit von 1Password liegt. Wer Vollmachten hat (Vorsorgevollmacht, Bankvollmacht) und wo Testament oder Patientenverfügung liegen. Wen man zuerst anruft (Steuerberater, Versicherungsmakler).";

/** Stammdaten → Notfall: household notes and the PDF for the paper folder. */
export function EmergencyPanel({ isAdmin }: { isAdmin: boolean }) {
  const client = useQueryClient();
  const notes = useQuery({ queryKey: ["emergency-notes"], queryFn: () => api<Notes>("/emergency/notes") });
  const [text, setText] = useState("");
  useEffect(() => {
    if (notes.data) setText(notes.data.notes);
  }, [notes.data]);
  const save = useMutation({
    mutationFn: () => put<Notes>("/emergency/notes", { notes: text }),
    onSuccess: (data) => client.setQueryData(["emergency-notes"], data),
  });
  const changed = notes.data !== undefined && text !== notes.data.notes;

  return (
    <>
      <Card
        title="Notfall-Übersicht"
        description="Ein PDF für den Notfallordner: alle laufenden und gekündigten Verträge, die du siehst, je Person mit Anbieter, Nummern, Kontakt, Beitrag und wie man kündigt. Vorne stehen eure Hinweise."
      >
        <a
          href="/api/emergency/pdf"
          className="inline-flex items-center gap-2 rounded-[var(--radius-control)] bg-accent px-4 py-2.5 font-medium text-white hover:bg-accent-ink"
        >
          <FileDown className="h-4 w-4" strokeWidth={2} />
          PDF herunterladen
        </a>
        <p className="mt-3 text-sm text-muted">
          Druck sie aus und leg sie in den Ordner. Nach größeren Änderungen (neuer Vertrag,
          Kündigung) einfach neu ausdrucken; das Datum steht auf jeder Seite.
        </p>
      </Card>

      <Card
        title="Hinweise für den Notfall"
        description="Steht vorne in der Übersicht. Gilt für den ganzen Haushalt."
      >
        <p className="mb-4 flex items-start gap-2 rounded-[var(--radius-control)] bg-soon-soft px-3.5 py-2.5 text-sm text-[#7a5206]">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
          Keine Passwörter, PINs oder TANs hier eintragen. Schreib nur, wo etwas liegt.
        </p>
        <TextArea
          label="Hinweise"
          value={text}
          onChange={setText}
          hint={EXAMPLE}
          disabled={!isAdmin}
        />
        {isAdmin ? (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button disabled={!changed || save.isPending} onClick={() => save.mutate()}>
              {save.isPending ? "Speichert …" : "Hinweise speichern"}
            </Button>
            {save.isSuccess && !changed && <span className="text-sm text-ok">Gespeichert</span>}
            <ErrorText error={save.error} />
          </div>
        ) : (
          <p className="mt-3 text-sm text-muted">Ändern dürfen nur Verwalter.</p>
        )}
      </Card>
    </>
  );
}
