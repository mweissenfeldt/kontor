import { AlertCircle } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

/** Centered card for sign-in and two-factor screens. */
export function AuthCard({
  title,
  description,
  children,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
}) {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center bg-canvas px-4 py-10">
      <div className="w-full max-w-[400px]">
        <div className="mb-8 flex items-center gap-2.5">
          <img src="/favicon.svg" alt="" className="h-9 w-9" />
          <span className="text-lg font-semibold tracking-tight">Kontor</span>
        </div>
        <section className="rounded-[var(--radius-panel)] border border-line bg-surface p-7 shadow-[0_1px_2px_rgba(22,35,43,0.04),0_8px_24px_-12px_rgba(22,35,43,0.12)]">
          <h1 className="text-[22px] font-semibold tracking-tight">{title}</h1>
          {description && <p className="mt-1.5 text-[15px] text-muted">{description}</p>}
          <div className="mt-6">{children}</div>
        </section>
        <p className="mt-6 text-center text-xs text-muted">Verträge, Fristen und Kosten des Haushalts</p>
      </div>
    </main>
  );
}

const control =
  "w-full rounded-[var(--radius-control)] border border-line bg-surface px-3.5 py-2.5 text-[15px] outline-none transition-colors placeholder:text-unknown focus:border-accent focus:ring-4 focus:ring-accent-soft";

export function Field({
  label,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="mb-4 block">
      <span className="mb-1.5 block text-sm font-medium">{label}</span>
      <input {...props} className={control} />
    </label>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "link" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary:
    "rounded-[var(--radius-control)] bg-accent px-4 py-2.5 font-medium text-white hover:bg-accent-ink",
  secondary:
    "rounded-[var(--radius-control)] border border-line bg-surface px-4 py-2.5 font-medium hover:border-muted/40 hover:bg-canvas",
  ghost: "rounded-[var(--radius-control)] px-3 py-2 font-medium text-muted hover:bg-canvas hover:text-ink",
  link: "text-sm text-muted underline-offset-4 hover:text-ink hover:underline",
  danger: "text-sm font-medium text-urgent underline-offset-4 hover:underline",
};

export function Button({
  variant = "primary",
  block = false,
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; block?: boolean }) {
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 text-[15px] transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
        block ? "w-full" : ""
      } ${VARIANTS[variant]} ${className}`}
    />
  );
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  return (
    <p
      role="alert"
      className="mb-4 flex items-start gap-2 rounded-[var(--radius-control)] bg-urgent-soft px-3.5 py-2.5 text-sm text-urgent"
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={2} />
      <span>{message}</span>
    </p>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  children,
}: {
  icon: React.ComponentType<{ className?: string; strokeWidth?: number }>;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-[var(--radius-panel)] border border-dashed border-line bg-surface px-6 py-12 text-center">
      <span className="mb-4 grid h-12 w-12 place-items-center rounded-full bg-accent-soft text-accent">
        <Icon className="h-5 w-5" strokeWidth={1.75} />
      </span>
      <p className="font-medium">{title}</p>
      {children && <div className="mt-1.5 max-w-sm text-sm text-muted">{children}</div>}
    </div>
  );
}
