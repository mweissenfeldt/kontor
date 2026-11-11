import { LifeBuoy, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

const key = (userId: string) => `kontor.welcome.dismissed.${userId}`;

function dismissed(userId: string): boolean {
  try {
    return localStorage.getItem(key(userId)) === "1";
  } catch {
    return false;
  }
}

/** First visit on the overview: points new household members to the introduction. */
export function WelcomeCard({ userId, firstName }: { userId: string; firstName: string }) {
  const [hidden, setHidden] = useState(() => dismissed(userId));
  if (hidden) return null;
  const hide = () => {
    try {
      localStorage.setItem(key(userId), "1");
    } catch {
      /* storage unavailable: hide for this visit only */
    }
    setHidden(true);
  };
  return (
    <section className="mb-6 flex items-start gap-4 rounded-[var(--radius-panel)] border border-accent/30 bg-accent-soft p-5">
      <LifeBuoy className="mt-0.5 h-6 w-6 shrink-0 text-accent" strokeWidth={1.75} />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">Willkommen bei Kontor, {firstName}</p>
        <p className="mt-1 text-[15px] leading-relaxed">
          Die Einführung erklärt in fünf Minuten, was Kontor macht und wie du anfängst. Später hilft „Hilfe“ neben jeder Überschrift genau zu der Seite,
          auf der du gerade bist.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-4">
          <Link
            to="/hilfe"
            onClick={hide}
            className="inline-flex items-center rounded-[var(--radius-control)] bg-accent px-4 py-2 text-[15px] font-medium text-white hover:bg-accent-ink"
          >
            Einführung öffnen
          </Link>
          <button onClick={hide} className="text-sm text-muted hover:text-ink">
            Nicht mehr anzeigen
          </button>
        </div>
      </div>
      <button onClick={hide} aria-label="Hinweis schließen" className="rounded-full p-1 text-muted hover:bg-surface hover:text-ink">
        <X className="h-4 w-4" />
      </button>
    </section>
  );
}
