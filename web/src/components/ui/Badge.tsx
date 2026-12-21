import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

type Tone =
  "neutral" | "brand" | "success" | "warning" | "danger" | "info" | "violet";

const tones: Record<Tone, string> = {
  neutral: "text-fg-2 ring-line-strong/80 [&>.dot]:bg-subtle",
  brand: "text-accent-fg ring-brand-500/25 [&>.dot]:bg-brand-500",
  success:
    "text-emerald-700 ring-emerald-600/20 dark:text-emerald-400 dark:ring-emerald-400/25 [&>.dot]:bg-emerald-500",
  warning:
    "text-amber-700 ring-amber-600/25 dark:text-amber-400 dark:ring-amber-400/25 [&>.dot]:bg-amber-500",
  danger:
    "text-red-700 ring-red-600/20 dark:text-red-400 dark:ring-red-400/25 [&>.dot]:bg-red-500",
  info: "text-sky-700 ring-sky-600/20 dark:text-sky-400 dark:ring-sky-400/25 [&>.dot]:bg-sky-500",
  violet:
    "text-violet-700 ring-violet-600/20 dark:text-violet-400 dark:ring-violet-400/25 [&>.dot]:bg-violet-500",
};

export function Badge({
  tone = "neutral",
  children,
  className,
  dot,
  icon,
  title,
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
  dot?: boolean;
  icon?: ReactNode;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex h-[22px] max-w-full items-center gap-1.5 rounded-[6px] bg-surface px-1.5 text-[12px] font-medium ring-1 ring-inset [&_svg]:size-3.5",
        tones[tone],
        className,
      )}
    >
      {dot && <span className="dot size-1.5 shrink-0 rounded-full" />}
      {icon}
      <span className="truncate">{children}</span>
    </span>
  );
}
