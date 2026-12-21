import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "../../lib/utils";

const control =
  "w-full rounded-[8px] border border-line-strong/80 bg-surface text-[13.5px] text-fg placeholder:text-subtle shadow-[0_1px_0_rgb(0_0_0/0.02)] transition-[border-color,box-shadow] duration-150 outline-none hover:border-line-strong focus:border-brand-500 focus:ring-[3px] focus:ring-(--wb-ring) disabled:cursor-not-allowed disabled:bg-surface-2 disabled:text-muted aria-invalid:border-red-500 dark:border-line-strong dark:bg-surface-2/40";

/** Free-text input types get `dir="auto"` so Arabic and English render correctly in either UI language. */
const FREE_TEXT_TYPES = new Set(["text", "search"]);

export const Input = forwardRef<
  HTMLInputElement,
  InputHTMLAttributes<HTMLInputElement>
>(function Input({ className, dir, ...rest }, ref) {
  const autoDir = FREE_TEXT_TYPES.has(rest.type ?? "text") ? "auto" : undefined;
  return (
    <input
      ref={ref}
      dir={dir ?? autoDir}
      className={cn(control, "h-8 px-2.5", className)}
      {...rest}
    />
  );
});

export const Textarea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement>
>(function Textarea({ className, dir = "auto", ...rest }, ref) {
  return (
    <textarea
      ref={ref}
      dir={dir}
      className={cn(control, "min-h-20 px-2.5 py-2 leading-relaxed", className)}
      {...rest}
    />
  );
});

export const Select = forwardRef<
  HTMLSelectElement,
  SelectHTMLAttributes<HTMLSelectElement>
>(function Select({ className, children, ...rest }, ref) {
  return (
    <div className="relative">
      <select
        ref={ref}
        className={cn(
          control,
          "h-8 cursor-pointer appearance-none ps-2.5 pe-8",
          className,
        )}
        {...rest}
      >
        {children}
      </select>
      <ChevronDown className="pointer-events-none absolute end-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted" />
    </div>
  );
});

type FieldProps = {
  label: ReactNode;
  hint?: ReactNode;
  error?: string | null;
  optional?: string;
  className?: string;
  children: (id: string) => ReactNode;
  aside?: ReactNode;
};

/** Label + control + hint/error, wiring up `htmlFor`. */
export function Field({
  label,
  hint,
  error,
  optional,
  className,
  children,
  aside,
}: FieldProps) {
  const id = useId();
  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-[12.5px] font-medium text-fg-2">
          {label}
          {optional && (
            <span className="ms-1.5 font-normal text-subtle">({optional})</span>
          )}
        </label>
        {aside}
      </div>
      {children(id)}
      {error ? (
        <p className="text-[12.5px] text-red-600 dark:text-red-400">{error}</p>
      ) : hint ? (
        <p className="text-[12.5px] text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

export function Checkbox({
  checked,
  onChange,
  className,
  ...rest
}: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "onChange"> & {
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <input
      type="checkbox"
      checked={checked}
      onChange={(e) => onChange(e.target.checked)}
      className={cn(
        "size-4 shrink-0 cursor-pointer rounded border-line-strong accent-brand-500 focus-visible:ring-4 focus-visible:ring-(--wb-ring) focus-visible:outline-none",
        className,
      )}
      {...rest}
    />
  );
}
