import type { ReactNode } from "react";

const control =
  "w-full rounded-lg border border-line bg-white px-3 py-2 text-sm outline-none focus:border-brass focus:ring-2 focus:ring-brass-soft disabled:bg-paper";

interface BaseProps {
  label: string;
  error?: string;
  hint?: string;
  className?: string;
}

function Wrap({ label, error, hint, className = "", children }: BaseProps & { children: ReactNode }) {
  return (
    <label className={`block ${className}`}>
      <span className="mb-1 block text-xs font-medium text-ink-soft">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-ink-soft">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-700">{error}</span>}
    </label>
  );
}

export function TextInput({
  value,
  onChange,
  type = "text",
  disabled,
  required,
  ...base
}: BaseProps & {
  value: string | number | null | undefined;
  onChange: (value: string) => void;
  type?: string;
  disabled?: boolean;
  required?: boolean;
}) {
  return (
    <Wrap {...base}>
      <input
        className={control}
        type={type}
        value={value ?? ""}
        disabled={disabled}
        required={required}
        step={type === "number" ? "any" : undefined}
        onChange={(e) => onChange(e.target.value)}
      />
    </Wrap>
  );
}

export function Select({
  value,
  onChange,
  options,
  empty,
  disabled,
  ...base
}: BaseProps & {
  value: string | null | undefined;
  onChange: (value: string | null) => void;
  options: { value: string; label: string }[];
  empty?: string;
  disabled?: boolean;
}) {
  return (
    <Wrap {...base}>
      <select
        className={control}
        value={value ?? ""}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value || null)}
      >
        {empty !== undefined && <option value="">{empty}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </Wrap>
  );
}

export function TextArea({
  value,
  onChange,
  disabled,
  ...base
}: BaseProps & {
  value: string | null | undefined;
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  return (
    <Wrap {...base}>
      <textarea
        className={`${control} min-h-24`}
        value={value ?? ""}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
      />
    </Wrap>
  );
}

export function Checkbox({
  label,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  );
}

export const toNumber = (value: string): number | null => (value === "" ? null : Number(value));
export const toText = (value: string): string | null => (value.trim() === "" ? null : value);
