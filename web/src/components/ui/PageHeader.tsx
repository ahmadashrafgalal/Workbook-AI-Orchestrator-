import type { ReactNode } from "react";
import { cn, initials } from "../../lib/utils";

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  eyebrow?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3",
        className,
      )}
    >
      <div className="min-w-0">
        {eyebrow && <div className="mb-2">{eyebrow}</div>}
        <h1 className="text-[20px] leading-7 font-semibold text-fg">{title}</h1>
        {description && (
          <p className="mt-1 max-w-2xl text-[13.5px] text-muted">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2">{actions}</div>
      )}
    </div>
  );
}

const avatarTones = [
  "bg-[#e8f0ff] text-[#0047b3] dark:bg-[#0066ff]/20 dark:text-[#8db8ff]",
  "bg-[#e6f6f4] text-[#0f766e] dark:bg-teal-400/15 dark:text-teal-300",
  "bg-[#fdf0e6] text-[#b45309] dark:bg-amber-400/15 dark:text-amber-300",
  "bg-[#f1ecfd] text-[#6d28d9] dark:bg-violet-400/15 dark:text-violet-300",
  "bg-[#fde9ee] text-[#be123c] dark:bg-rose-400/15 dark:text-rose-300",
];

function hashOf(value: string) {
  let hash = 0;
  for (const ch of value) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return hash;
}

export function Avatar({
  name,
  className,
}: {
  name: string;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex size-7 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold",
        avatarTones[hashOf(name) % avatarTones.length],
        className,
      )}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  );
}
