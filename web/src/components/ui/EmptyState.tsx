import type { ReactNode } from "react";
import { cn } from "../../lib/utils";

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
  compact,
}: {
  icon: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center text-center",
        compact
          ? "px-4 py-8"
          : "relative overflow-hidden rounded-[10px] border border-line bg-surface px-6 py-16",
        className,
      )}
    >
      {!compact && (
        <div
          className="wb-dots pointer-events-none absolute inset-0 opacity-60 [mask-image:radial-gradient(ellipse_at_center,black_10%,transparent_65%)]"
          aria-hidden="true"
        />
      )}
      <div className="relative mb-4 flex size-10 items-center justify-center rounded-[10px] border border-line bg-surface text-fg-2 shadow-[0_1px_0_var(--wb-line),0_4px_12px_-6px_rgb(0_0_0/0.15)] [&_svg]:size-[18px]">
        {icon}
      </div>
      <h3 className="relative text-[14px] font-semibold text-fg">{title}</h3>
      {description && (
        <p className="relative mt-1 max-w-sm text-[13px] leading-relaxed text-muted">
          {description}
        </p>
      )}
      {action && <div className="relative mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
  retryLabel,
}: {
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
}) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-[10px] border border-red-200 bg-red-50/60 px-6 py-10 text-center dark:border-red-500/25 dark:bg-red-500/5">
      <p className="text-sm text-red-700 dark:text-red-300">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="text-[13px] font-medium text-brand-600 hover:underline dark:text-brand-300"
        >
          {retryLabel ?? "Retry"}
        </button>
      )}
    </div>
  );
}
