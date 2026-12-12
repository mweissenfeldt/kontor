import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { type FormEvent, useState } from "react";

import { api, del, post } from "../api";
import { Card } from "../components/Layout";
import { Button, ErrorText } from "../components/ui";
import { formatDateTime } from "../types";

type Token = { id: string; name: string; created_at: string; last_used_at: string | null };
type Created = Token & { token: string };

const input =
  "w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 py-2 text-sm outline-none focus:border-accent focus:ring-4 focus:ring-accent-soft";

/** Stammdaten → Claude: device tokens for the read-only MCP server. */
export function ClaudePanel({ isAdmin }: { isAdmin: boolean }) {
  const client = useQueryClient();
  const tokens = useQuery({
    queryKey: ["mcp-tokens"],
    queryFn: () => api<Token[]>("/mcp-tokens"),
    enabled: isAdmin,
  });
  const [name, setName] = useState("");
  const [created, setCreated] = useState<Created | null>(null);
  const [copied, setCopied] = useState(false);

  const create = useMutation({
    mutationFn: () => post<Created>("/mcp-tokens", { name }),
    onSuccess: (data) => {
      setCreated(data);
      setCopied(false);
      setName("");
      client.invalidateQueries({ queryKey: ["mcp-tokens"] });
    },
  });
  const remove = useMutation({
    mutationFn: (id: string) => del(`/mcp-tokens/${id}`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["mcp-tokens"] }),
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    if (name.trim()) create.mutate();
  }

  const url = `${window.location.origin}/api/mcp`;
  const command = created
    ? `claude mcp add --transport http kontor ${url} \\\n  --header "Authorization: Bearer ${created.token}" \\\n  --header "CF-Access-Client-Id: <Client-ID>" \\\n  --header "CF-Access-Client-Secret: <Client-Secret>"`
    : "";

  if (!isAdmin) {
    return (
      <Card title="Zugriff für Claude" className="lg:col-span-2">
        <p className="text-sm text-muted">Zugänge für Claude legen nur Verwalter an.</p>
      </Card>
    );
  }

  return (
    <>
      <Card
        title="Zugänge"
        description="Ein Zugang je Gerät. Claude sieht damit dieselben Verträge wie du, kann aber nichts ändern."
      >
        {created && (
          <div className="mb-5 space-y-3 rounded-[var(--radius-control)] bg-soon-soft p-4 text-sm text-[#7a5206]">
            <p className="flex items-start gap-2 font-medium">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
              Zugang „{created.name}“ angelegt. Kopier den Befehl jetzt: Das Token wird nur dieses eine Mal angezeigt.
            </p>
            <pre className="overflow-x-auto whitespace-pre rounded-[var(--radius-control)] bg-surface p-3 font-mono text-xs text-ink">
              {command}
            </pre>
            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="secondary"
                onClick={() => navigator.clipboard.writeText(command).then(() => setCopied(true))}
              >
                <Copy className="h-4 w-4" /> Befehl kopieren
              </Button>
              {copied && <span className="text-ok">Kopiert</span>}
              <button className="text-muted underline" onClick={() => setCreated(null)}>
                Fertig
              </button>
            </div>
          </div>
        )}
        {tokens.data?.length ? (
          <ul className="divide-y divide-line">
            {tokens.data.map((t) => (
              <li key={t.id} className="flex items-center gap-3 py-2.5">
                <KeyRound className="h-4 w-4 shrink-0 text-muted" />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{t.name}</p>
                  <p className="truncate text-xs text-muted">
                    Angelegt {formatDateTime(t.created_at)} ·{" "}
                    {t.last_used_at ? `zuletzt genutzt ${formatDateTime(t.last_used_at)}` : "noch nicht genutzt"}
                  </p>
                </div>
                <button
                  aria-label="Zugang löschen"
                  title="Zugang löschen"
                  onClick={() => {
                    if (confirm(`Zugang „${t.name}“ löschen? Claude auf diesem Gerät kommt danach nicht mehr an Kontor.`))
                      remove.mutate(t.id);
                  }}
                  className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-urgent"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        ) : (
          !tokens.isLoading && <p className="text-sm text-muted">Noch kein Zugang angelegt.</p>
        )}
        <ErrorText error={tokens.error ?? remove.error} />
      </Card>
      <Card
        title="Zugriff für Claude"
        description="Frag Claude zum Beispiel: „Was läuft im Dezember aus?“ oder „Was kosten uns die Versicherungen im Jahr?“"
      >
        <div className="space-y-4 text-sm">
          <p className="text-muted">
            Claude liest Verträge, Fristen und Kosten. Kontoumsätze, Mandatsreferenzen und Bankdaten der Anbieter gibt Kontor nicht heraus.
          </p>
          <form onSubmit={submit} className="space-y-3">
            <label className="block">
              <span className="mb-1.5 block text-sm font-medium">Neuer Zugang für</span>
              <input className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="z. B. MacBook" />
            </label>
            <Button type="submit" disabled={!name.trim() || create.isPending}>
              <Plus className="h-4 w-4" /> Zugang anlegen
            </Button>
            <ErrorText error={create.error} />
          </form>
        </div>
      </Card>
    </>
  );
}
