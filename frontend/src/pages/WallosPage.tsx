import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { post } from "../api";
import { Card, PageTitle } from "../components/Layout";
import { ErrorText } from "../components/ui";
import { formatDate } from "../types";

interface Row {
  name: string;
  price: string;
  currency: string;
  interval_months: string;
  monthly_cost: string;
  category: string | null;
  next_payment: string | null;
  contract_id: string | null;
  contract_title: string | null;
}

const money = (value: string, currency: string) =>
  `${Number(value).toLocaleString("de-DE", { minimumFractionDigits: 2 })} ${currency}`;

export function WallosPage() {
  const compare = useMutation({
    mutationFn: async (file: File) =>
      post<Row[]>("/wallos/compare", { filename: file.name, content: await file.text() }),
  });
  const rows = compare.data ?? [];
  const missing = rows.filter((r) => !r.contract_id);

  return (
    <>
      <PageTitle>Wallos-Abgleich</PageTitle>
      <Card>
        <p className="mb-3 text-sm text-ink-soft">
          In Wallos unter Profil den Export als JSON oder CSV herunterladen und hier auswählen.
          Kontor vergleicht die aktiven Abos mit den erfassten Verträgen; nichts wird automatisch
          übernommen.
        </p>
        <input
          type="file"
          accept=".json,.csv,application/json,text/csv"
          className="text-sm"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) compare.mutate(file);
          }}
        />
        <div className="mt-3">
          <ErrorText error={compare.error} />
        </div>
      </Card>

      {compare.isSuccess && (
        <div className="mt-4">
          <Card title={`${missing.length} von ${rows.length} Abos noch nicht in Kontor`}>
            <ul className="divide-y divide-line">
              {[...missing, ...rows.filter((r) => r.contract_id)].map((r) => (
                <li key={r.name} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{r.name}</p>
                    <p className="text-xs text-ink-soft">
                      {[
                        money(r.price, r.currency) +
                          (Number(r.interval_months) === 1
                            ? " / Monat"
                            : ` / ${Number(r.interval_months)} Monate`),
                        r.category,
                        r.next_payment && `nächste Zahlung ${formatDate(r.next_payment)}`,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  </div>
                  {r.contract_id ? (
                    <Link to={`/vertraege/${r.contract_id}`} className="text-sm text-emerald-700">
                      erfasst als „{r.contract_title}“
                    </Link>
                  ) : (
                    <Link
                      to={`/vertraege/neu?title=${encodeURIComponent(r.name)}`}
                      className="rounded-lg border border-line px-3 py-1 text-sm hover:border-ink-soft"
                    >
                      Erfassen
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </>
  );
}
