import type { TrafficLight as Light } from "../types";

const STYLES: Record<Light, { dot: string; label: string }> = {
  red: { dot: "bg-red-600", label: "Jetzt handeln" },
  yellow: { dot: "bg-amber-500", label: "Demnächst" },
  green: { dot: "bg-emerald-600", label: "Kein Handlungsbedarf" },
  grey: { dot: "bg-gray-400", label: "Angaben fehlen" },
};

export function TrafficLight({ light, withLabel = false }: { light: Light; withLabel?: boolean }) {
  const style = STYLES[light];
  return (
    <span className="inline-flex items-center gap-1.5" title={style.label}>
      <span className={`inline-block h-2.5 w-2.5 rounded-full ${style.dot}`} />
      {withLabel && <span className="text-sm">{style.label}</span>}
      {!withLabel && <span className="sr-only">{style.label}</span>}
    </span>
  );
}
