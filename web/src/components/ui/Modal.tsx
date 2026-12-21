import {
  useEffect,
  useId,
  useRef,
  type FormEvent,
  type ReactNode,
} from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { cn } from "../../lib/utils";
import { useI18n } from "../../i18n";

type ModalProps = {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  size?: "sm" | "md" | "lg";
  /** When set, the body is wrapped in a <form> and Enter submits. */
  onSubmit?: () => void;
  /** Prevent closing via overlay/Escape (e.g. while a request is in flight). */
  locked?: boolean;
  icon?: ReactNode;
};

const widths = { sm: "max-w-md", md: "max-w-lg", lg: "max-w-2xl" };

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  footer,
  size = "md",
  onSubmit,
  locked,
  icon,
}: ModalProps) {
  const { t } = useI18n();
  const panelRef = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  const lockedRef = useRef(locked);
  lockedRef.current = locked;

  useEffect(() => {
    if (!open) return;
    const previouslyFocused = document.activeElement as HTMLElement | null;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !lockedRef.current) {
        e.stopPropagation();
        onCloseRef.current();
      }
      if (e.key === "Tab" && panelRef.current) {
        // Basic focus trap.
        const focusables = panelRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
        );
        if (focusables.length === 0) return;
        const first = focusables[0]!;
        const last = focusables[focusables.length - 1]!;
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    // Focus the first field (or the panel) once mounted.
    const id = window.setTimeout(() => {
      const target =
        panelRef.current?.querySelector<HTMLElement>("[data-autofocus]") ??
        panelRef.current?.querySelector<HTMLElement>(
          "input:not([disabled]), textarea:not([disabled]), select:not([disabled])",
        ) ??
        panelRef.current;
      target?.focus();
    }, 20);
    return () => {
      window.clearTimeout(id);
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
      previouslyFocused?.focus?.();
    };
  }, [open]);

  if (!open) return null;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit?.();
  };

  const inner = (
    <>
      <div className="flex items-start gap-3 px-6 pt-5 pb-1">
        {icon}
        <div className="min-w-0 flex-1">
          <h2 id={titleId} className="text-[15px] font-semibold text-fg">
            {title}
          </h2>
          {description && (
            <p className="mt-1 text-[13px] leading-relaxed text-muted">
              {description}
            </p>
          )}
        </div>
        <button
          type="button"
          onClick={() => !locked && onClose()}
          className="-me-2 -mt-1 rounded-lg p-1.5 text-muted transition-colors outline-none hover:bg-surface-2 hover:text-fg focus-visible:ring-4 focus-visible:ring-(--wb-ring)"
          aria-label={t.common.close}
        >
          <X className="size-4" />
        </button>
      </div>
      {children && <div className="space-y-4 px-6 py-4">{children}</div>}
      {footer && (
        <div className="flex flex-wrap items-center justify-end gap-2 rounded-b-[12px] border-t border-line bg-surface-2/50 px-6 py-3">
          {footer}
        </div>
      )}
    </>
  );

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center p-0 sm:items-center sm:p-4">
      <div
        className="absolute inset-0 animate-fade-in bg-black/30 dark:bg-black/60"
        onClick={() => !locked && onClose()}
        aria-hidden="true"
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={cn(
          "relative max-h-[92vh] w-full animate-pop-in overflow-y-auto rounded-t-2xl border border-line bg-surface shadow-pop outline-none sm:rounded-xl",
          widths[size],
        )}
      >
        {onSubmit ? <form onSubmit={handleSubmit}>{inner}</form> : inner}
      </div>
    </div>,
    document.body,
  );
}
