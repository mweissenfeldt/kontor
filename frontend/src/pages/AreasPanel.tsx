import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Check, Pencil, Plus, Trash2, X } from "lucide-react";
import { type FormEvent, useState } from "react";

import { del, post, put } from "../api";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { useAreas } from "../queries";
import type { AreaItem } from "../types";

const input =
  "w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 py-2 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft";

/** Areas (Bereiche): names and order used by Kosten, Übersicht, filters and Metabase. */
export function AreasPanel({ isAdmin }: { isAdmin: boolean }) {
  const areas = useAreas();
  const client = useQueryClient();
  const list = areas.data ?? [];
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["areas"] });
    client.invalidateQueries({ queryKey: ["contracts"] });
  };

  const [editing, setEditing] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [newName, setNewName] = useState("");

  const rename = useMutation({
    mutationFn: (a: AreaItem) => put(`/areas/${a.id}`, { name }),
    onSuccess: () => {
      setEditing(null);
      refresh();
    },
  });
  // Moving swaps positions with the neighbour; positions are rewritten 0..n so they stay unique.
  const move = useMutation({
    mutationFn: async ({ index, by }: { index: number; by: number }) => {
      const order = [...list];
      const [item] = order.splice(index, 1);
      order.splice(index + by, 0, item);
      await Promise.all(
        order.map((a, position) =>
          a.position === position ? null : put(`/areas/${a.id}`, { name: a.name, position }),
        ),
      );
    },
    onSuccess: refresh,
  });
  const remove = useMutation({ mutationFn: (a: AreaItem) => del(`/areas/${a.id}`), onSuccess: refresh });
  const create = useMutation({
    mutationFn: () => post("/areas", { name: newName }),
    onSuccess: () => {
      setNewName("");
      refresh();
    },
  });

  function submitNew(e: FormEvent) {
    e.preventDefault();
    if (newName.trim()) create.mutate();
  }

  return (
    <>
      <Card>
        <ul className="divide-y divide-line">
          {list.map((a, i) => (
            <li key={a.id} className="flex items-center gap-3 py-2.5">
              {editing === a.id ? (
                <form
                  className="flex flex-1 items-center gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (name.trim()) rename.mutate(a);
                  }}
                >
                  <input autoFocus aria-label="Name des Bereichs" className={input} value={name} onChange={(e) => setName(e.target.value)} />
                  <button type="submit" aria-label="Speichern" className="rounded-full p-1.5 text-accent hover:bg-canvas">
                    <Check className="h-4 w-4" />
                  </button>
                  <button type="button" aria-label="Abbrechen" onClick={() => setEditing(null)} className="rounded-full p-1.5 text-muted hover:bg-canvas">
                    <X className="h-4 w-4" />
                  </button>
                </form>
              ) : (
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{a.name}</p>
                  <p className="truncate text-xs text-muted">
                    {a.type_count === 1 ? "1 Vertragsart" : `${a.type_count} Vertragsarten`} · Kürzel {a.key}
                  </p>
                </div>
              )}
              {isAdmin && editing !== a.id && (
                <div className="flex items-center gap-1 text-muted">
                  <button aria-label="Nach oben" disabled={i === 0 || move.isPending} onClick={() => move.mutate({ index: i, by: -1 })} className="rounded-full p-1.5 hover:bg-canvas hover:text-ink disabled:opacity-30">
                    <ArrowUp className="h-4 w-4" />
                  </button>
                  <button
                    aria-label="Nach unten"
                    disabled={i === list.length - 1 || move.isPending}
                    onClick={() => move.mutate({ index: i, by: 1 })}
                    className="rounded-full p-1.5 hover:bg-canvas hover:text-ink disabled:opacity-30"
                  >
                    <ArrowDown className="h-4 w-4" />
                  </button>
                  <button
                    aria-label="Umbenennen"
                    onClick={() => {
                      setEditing(a.id);
                      setName(a.name);
                    }}
                    className="rounded-full p-1.5 hover:bg-canvas hover:text-ink"
                  >
                    <Pencil className="h-4 w-4" />
                  </button>
                  <button
                    aria-label="Löschen"
                    disabled={a.type_count > 0}
                    title={a.type_count > 0 ? "Wird von Vertragsarten genutzt" : "Bereich löschen"}
                    onClick={() => {
                      if (confirm(`Bereich „${a.name}“ löschen?`)) remove.mutate(a);
                    }}
                    className="rounded-full p-1.5 hover:bg-canvas hover:text-urgent disabled:opacity-30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
        <ErrorText error={areas.error ?? rename.error ?? move.error ?? remove.error} />
      </Card>
      <Card title="Bereiche" description="Bereiche gruppieren Vertragsarten für Kosten, Übersicht, Filter und Metabase.">
        <div className="space-y-4 text-sm">
          <p className="text-muted">
            Umbenennen wirkt sofort in allen Auswertungen. Das Kürzel bleibt fest, damit Links und Regeln weiter passen. Löschen geht nur, solange keine
            Vertragsart den Bereich nutzt.
          </p>
          {isAdmin ? (
            <form onSubmit={submitNew} className="space-y-3">
              <label className="block">
                <span className="mb-1.5 block text-sm font-medium">Neuer Bereich</span>
                <input className={input} value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="z. B. Haus & Garten" />
              </label>
              <Button type="submit" disabled={!newName.trim() || create.isPending}>
                <Plus className="h-4 w-4" /> Bereich anlegen
              </Button>
              <ErrorText error={create.error} />
            </form>
          ) : (
            <p className="text-muted">Bereiche ändern nur Verwalter.</p>
          )}
        </div>
      </Card>
    </>
  );
}
