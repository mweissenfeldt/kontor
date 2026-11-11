import type { TrafficLight as Light } from "../types";

export const LIGHT: Record<Light, { label: string; dot: string; chip: string }> = {
  red: { label: "Jetzt handeln", dot: "bg-urgent", chip: "bg-urgent-soft text-urgent" },
  yellow: { label: "Demnächst", dot: "bg-soon", chip: "bg-soon-soft text-[#8a5b07]" },
  green: { label: "Kein Handlungsbedarf", dot: "bg-ok", chip: "bg-ok-soft text-ok" },
  grey: { label: "Angaben fehlen", dot: "bg-unknown", chip: "bg-unknown-soft text-muted" },
};

export function TrafficLight({ light, withLabel = false, label }: { light: Light; withLabel?: boolean; label?: string }) {
  const style = { ...LIGHT[light], label: label ?? LIGHT[light].label };
  if (withLabel) {
    return (
      <span
        className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${style.chip}`}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
        {style.label}
      </span>
    );
  }
  return (
    <span className="inline-flex" title={style.label}>
      <span className={`inline-block h-2.5 w-2.5 rounded-full ${style.dot}`} />
      <span className="sr-only">{style.label}</span>
    </span>
  );
}

/** Days left as a short phrase: "heute", "morgen", "in 12 Tagen", "seit 3 Tagen". */
export function daysPhrase(days: number | null): string {
  if (days === null) return "";
  if (days === 0) return "heute";
  if (days === 1) return "morgen";
  if (days < 0) return `seit ${-days} ${days === -1 ? "Tag" : "Tagen"}`;
  return `in ${days} Tagen`;
}
