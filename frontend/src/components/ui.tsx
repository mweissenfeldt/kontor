import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

export function AuthCard({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="h-8 w-8" />
          <span className="text-lg font-semibold tracking-tight">Kontor</span>
        </div>
        <section className="rounded-xl border border-line bg-white p-6 shadow-sm">
          <h1 className="mb-5 text-xl font-semibold">{title}</h1>
          {children}
        </section>
      </div>
    </main>
  );
}

export function Field({
  label,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className="mb-4 block">
      <span className="mb-1 block text-sm font-medium text-ink-soft">{label}</span>
      <input
        {...props}
        className="w-full rounded-lg border border-line bg-white px-3 py-2 outline-none focus:border-brass focus:ring-2 focus:ring-brass-soft"
      />
    </label>
  );
}

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "link" }) {
  const styles = {
    primary: "w-full rounded-lg bg-ink px-4 py-2.5 font-medium text-white hover:bg-ink-soft",
    secondary:
      "w-full rounded-lg border border-line bg-white px-4 py-2.5 font-medium hover:border-ink-soft",
    link: "text-sm text-ink-soft underline underline-offset-2 hover:text-ink",
  }[variant];
  return <button {...props} className={`${styles} disabled:opacity-50 ${className}`} />;
}

export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  const message = error instanceof Error ? error.message : String(error);
  return (
    <p role="alert" className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">
      {message}
    </p>
  );
}
