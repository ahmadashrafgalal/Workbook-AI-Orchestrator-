import { useEffect, useRef, useState } from "react";
import { Check, Copy } from "lucide-react";
import { cn, copyText } from "../../lib/utils";
import { useI18n } from "../../i18n";
import { useToast } from "./Toast";

export function CopyButton({
  value,
  className,
  label,
  variant = "icon",
}: {
  value: string;
  className?: string;
  label?: string;
  variant?: "icon" | "button" | "dark";
}) {
  const { t } = useI18n();
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const onClick = async () => {
    const ok = await copyText(value);
    if (!ok) {
      toast.error(t.common.copyFailed);
      return;
    }
    setCopied(true);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setCopied(false), 1600);
  };

  const Icon = copied ? Check : Copy;

  if (variant === "button") {
    return (
      <button
        type="button"
        onClick={onClick}
        className={cn(
          "inline-flex h-9 items-center gap-2 rounded-lg border border-line bg-surface px-3 text-sm font-medium text-fg shadow-card transition-colors outline-none hover:bg-surface-2 focus-visible:ring-4 focus-visible:ring-(--wb-ring)",
          className,
        )}
      >
        <Icon className={cn("size-4", copied && "text-emerald-500")} />
        {copied ? t.common.copied : (label ?? t.common.copy)}
      </button>
    );
  }

  return (
    <button
      type="button"
      onClick={onClick}
      title={copied ? t.common.copied : t.common.copy}
      aria-label={copied ? t.common.copied : t.common.copy}
      className={cn(
        "inline-flex size-8 shrink-0 items-center justify-center rounded-lg transition-colors outline-none focus-visible:ring-4 focus-visible:ring-(--wb-ring)",
        variant === "dark"
          ? "text-slate-400 hover:bg-white/10 hover:text-white"
          : "text-muted hover:bg-surface-2 hover:text-fg",
        className,
      )}
    >
      <Icon className={cn("size-4", copied && "text-emerald-500")} />
    </button>
  );
}
