import { ArrowRight, ChevronDown } from "lucide-react";
import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";

import { Card, PageTitle } from "../components/Layout";
import { FIRST_STEPS, GLOSSARY, TOPICS } from "../help/content";
import { TopicSections } from "../help/HelpPanel";

/** Introduction for new household members and the index of all help topics. */
export function HelpPage() {
  const { hash } = useLocation();

  // "/hilfe#contract" opens and scrolls to that topic (link from the page help).
  useEffect(() => {
    const id = hash.slice(1);
    if (!id) return;
    const el = document.getElementById(id);
    if (el instanceof HTMLDetailsElement) el.open = true;
    el?.scrollIntoView({ block: "start" });
  }, [hash]);

  return (
    <>
      <PageTitle description="Was Kontor macht, wie du anfängst und wo du was findest. Auf jeder Seite öffnet „Hilfe“ neben der Überschrift die passende Erklärung.">
        Hilfe und Einführung
      </PageTitle>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-6">
          <Card title="Kontor in einem Satz">
            <p className="text-[15px] leading-relaxed">
              Kontor sammelt alle Verträge des Haushalts an einem Ort, rechnet aus, bis wann man spätestens kündigen muss, und erinnert rechtzeitig
              daran. So verlängert sich nichts mehr unbemerkt, und alle im Haushalt sehen, was beschlossen ist.
            </p>
          </Card>

          <Card title="Erste Schritte" description="In dieser Reihenfolge lernst du Kontor am schnellsten kennen.">
            <ol className="space-y-4">
              {FIRST_STEPS.map((step, i) => (
                <li key={step.title} className="flex gap-3">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-accent-soft text-sm font-semibold text-accent-ink">
                    {i + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="font-medium">{step.title}</p>
                    <p className="mt-0.5 text-[15px] leading-relaxed text-muted">{step.text}</p>
                    {step.route && (
                      <Link to={step.route} className="mt-1 inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline">
                        Öffnen <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </Card>

          <Card title="Hilfe zu jeder Seite">
            <div className="divide-y divide-line">
              {TOPICS.map((topic) => (
                <details key={topic.key} id={topic.key} className="group scroll-mt-6 py-1">
                  <summary className="flex cursor-pointer list-none items-center gap-3 rounded-[var(--radius-control)] px-1 py-2.5 hover:bg-canvas">
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium">{topic.title}</span>
                      <span className="block text-sm text-muted">{topic.summary}</span>
                    </span>
                    <ChevronDown className="h-4 w-4 shrink-0 text-muted transition-transform group-open:rotate-180" />
                  </summary>
                  <div className="space-y-5 px-1 pt-2 pb-4">
                    <TopicSections topic={topic} />
                    {topic.route && (
                      <Link to={topic.route} className="inline-flex items-center gap-1 text-sm font-medium text-accent-ink hover:underline">
                        Seite öffnen <ArrowRight className="h-3.5 w-3.5" />
                      </Link>
                    )}
                  </div>
                </details>
              ))}
            </div>
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Begriffe">
            <dl className="space-y-4">
              {GLOSSARY.map((entry) => (
                <div key={entry.term}>
                  <dt className="font-medium">{entry.term}</dt>
                  <dd className="mt-0.5 text-[15px] leading-relaxed text-muted">{entry.text}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <Card title="Wenn etwas nicht klappt">
            <ul className="space-y-2 text-[15px] leading-relaxed text-muted">
              <li>Ein Dokument wird nicht gelesen: In Paperless prüfen, ob es Text enthält (bei Fotos manchmal nicht), dann „Neu lesen“.</li>
              <li>Kein Kündigungstag: Es fehlen Beginn oder Kündigungsfrist. Der Vertrag steht dann unter „Pflege“.</li>
              <li>Etwas ist gesperrt oder fehlt: Manche Aktionen dürfen nur Verwalter. Frag Marco.</li>
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}
