import type { ReactNode } from "react";

type FormFieldProps = {
  id: string;
  label: string;
  helperText?: string;
  error?: string | null;
  required?: boolean;
  optional?: boolean;
  className?: string;
  children: ReactNode;
};

export function fieldDescribedBy(id: string, helperText?: string, error?: string | null) {
  return [helperText ? `${id}-help` : null, error ? `${id}-error` : null].filter(Boolean).join(" ") || undefined;
}

export function FormField({ id, label, helperText, error, required, optional, className = "", children }: FormFieldProps) {
  return (
    <div className={`grid gap-1.5 ${className}`}>
      <label htmlFor={id} className="text-sm font-semibold text-slate-700">
        {label}
        {required ? <span className="ml-1 text-rose-700">(required)</span> : null}
        {optional ? <span className="ml-1 font-normal text-stone-500">(optional)</span> : null}
      </label>
      {children}
      {helperText ? (
        <p id={`${id}-help`} className="text-xs leading-5 text-stone-500">
          {helperText}
        </p>
      ) : null}
      {error ? (
        <p id={`${id}-error`} className="text-xs leading-5 text-rose-700">
          {error}
        </p>
      ) : null}
    </div>
  );
}

export function FieldHint({ children }: { children: ReactNode }) {
  return <p className="text-xs leading-5 text-stone-500">{children}</p>;
}
