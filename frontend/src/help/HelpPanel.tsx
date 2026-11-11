import { CircleHelp, X } from "lucide-react";
import { createContext, type ReactNode, useContext, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { type HelpTopic, topicFor } from "./content";

const HelpContext = createContext<{ open: (topic: HelpTopic) => void }>({ open: () => {} });

/** Holds the page help drawer; wraps the app layout. */
export function HelpProvider({ children }: { children: ReactNode }) {
  const [topic, setTopic] = useState<HelpTopic | null>(null);
  const { pathname } = useLocation();

  // Close when the page changes (e.g. after following a link inside the help).
  useEffect(() => setTopic(null), [pathname]);
  useEffect(() => {
    if (!topic) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setTopic(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [topic]);

  return (
    <HelpContext.Provider value={{ open: setTopic }}>
      {children}
      {topic && <HelpDrawer topic={topic} onClose={() => setTopic(null)} />}
    </HelpContext.Provider>
  );
}

/** "?" next to the page title: help for exactly this page. */
export function HelpButton() {
  const { open } = useContext(HelpContext);
  const { pathname, search } = useLocation();
  const topic = topicFor(pathname, search);
  if (!topic) return null;
  return (
    <button
      type="button"
      onClick={() => open(topic)}
      aria-label={`Hilfe: ${topic.title}`}
      title="Hilfe zu dieser Seite"
      className="inline-flex shrink-0 items-center gap-1 rounded-full border border-line bg-surface px-2.5 py-1 align-middle text-sm font-normal text-muted transition-colors hover:border-accent/50 hover:text-accent-ink"
    >
      <CircleHelp className="h-4 w-4" strokeWidth={1.75} />
      <span className="hidden sm:inline">Hilfe</span>
    </button>
  );
}

function HelpDrawer({ topic, onClose }: { topic: HelpTopic; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-ink/25" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={`Hilfe: ${topic.title}`}
        onClick={(e) => e.stopPropagation()}
        className="flex h-full w-full max-w-md flex-col bg-surface shadow-[0_0_40px_-12px_rgba(22,35,43,0.4)]"
      >
        <div className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
          <div>
            <p className="text-xs font-medium text-accent-ink">Hilfe</p>
            <h2 className="text-[19px] font-semibold tracking-tight">{topic.title}</h2>
            <p className="mt-0.5 text-sm text-muted">{topic.summary}</p>
          </div>
          <button onClick={onClose} aria-label="Hilfe schließen" className="rounded-full p-1.5 text-muted hover:bg-canvas hover:text-ink">
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="flex-1 space-y-6 overflow-y-auto px-5 py-5">
          <TopicSections topic={topic} />
        </div>
        <div className="border-t border-line px-5 py-3 text-sm">
          <Link to={`/hilfe#${topic.key}`} className="font-medium text-accent-ink hover:underline">
            Einführung und alle Hilfethemen
          </Link>
        </div>
      </aside>
    </div>
  );
}

export function TopicSections({ topic }: { topic: HelpTopic }) {
  return (
    <>
      {topic.sections.map((section) => (
        <section key={section.heading}>
          <h3 className="mb-2 text-sm font-semibold">{section.heading}</h3>
          <ul className="space-y-2 text-[15px] leading-relaxed">
            {section.points.map((point) => (
              <li key={point} className="flex gap-2.5">
                <span className="mt-[9px] h-1.5 w-1.5 shrink-0 rounded-full bg-accent/70" aria-hidden />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </>
  );
}
