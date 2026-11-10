import type { ReactNode } from "react";

const control =
  "w-full rounded-[var(--radius-control)] border border-line bg-surface px-3 py-2 text-[15px] outline-none transition-colors focus:border-accent focus:ring-4 focus:ring-accent-soft disabled:bg-canvas disabled:text-muted";

interface BaseProps {
  label: string;
  error?: string;
  hint?: string;
  className?: string;
}

function Wrap({ label, error, hint, className = "", children }: BaseProps & { children: ReactNode }) {
  return (
    <label className={`block ${className}`}>
      <span className="mb-1.5 block text-[13px] font-medium text-muted">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-muted">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-urgent">{error}</span>}
    </label>
  );
}

export function TextInput({
  value,
  onChange,
  type = "text",
  disabled,
  required,
  placeholder,
  ...base
}: BaseProps & {
  value: string | number | null | undefined;
  onChange: (value: string) => void;
  type?: string;
  disabled?: boolean;
  required?: boolean;
  placeholder?: string;
}) {
  return (
    <Wrap {...base}>
      <input
        className={control}
        type={type}
        value={value ?? ""}
        disabled={disabled}
        required={required}
        placeholder={placeholder}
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
        className={`${control} appearance-none bg-[length:16px] bg-[right_0.75rem_center] bg-no-repeat pr-9`}
        style={{
          backgroundImage:
            "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%235d6b72' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E\")",
        }}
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
  label: ReactNode;
  checked: boolean;
  onChange: (value: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2.5 text-[15px]">
      <input
        type="checkbox"
        className="h-[18px] w-[18px] rounded accent-[var(--color-accent)]"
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
