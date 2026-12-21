import { useEffect, useState, type ReactNode } from "react";
import { TriangleAlert } from "lucide-react";
import { Modal } from "./Modal";
import { Button } from "./Button";
import { Field, Input } from "./Field";
import { useI18n } from "../../i18n";
import { fmt } from "../../lib/utils";

type ConfirmDialogProps = {
  open: boolean;
  onClose: () => void;
  onConfirm: () => Promise<void> | void;
  title: ReactNode;
  description?: ReactNode;
  confirmLabel?: string;
  /** If provided, the user must type this exact text to enable the confirm button. */
  confirmText?: string;
  tone?: "danger" | "primary";
};

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  confirmLabel,
  confirmText,
  tone = "danger",
}: ConfirmDialogProps) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const [typed, setTyped] = useState("");

  useEffect(() => {
    if (open) {
      setTyped("");
      setBusy(false);
    }
  }, [open]);

  const blocked =
    confirmText !== undefined && typed.trim() !== confirmText.trim();

  const run = async () => {
    if (blocked || busy) return;
    setBusy(true);
    try {
      await onConfirm();
      onClose();
    } catch {
      /* caller reports the error via toast */
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      locked={busy}
      size="sm"
      title={title}
      description={description}
      onSubmit={run}
      icon={
        tone === "danger" ? (
          <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-red-50 text-red-600 dark:bg-red-500/15 dark:text-red-400">
            <TriangleAlert className="size-4.5" />
          </div>
        ) : undefined
      }
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            {t.common.cancel}
          </Button>
          <Button
            type="submit"
            variant={tone === "danger" ? "danger" : "primary"}
            loading={busy}
            disabled={blocked}
            data-autofocus={confirmText === undefined ? true : undefined}
          >
            {confirmLabel ?? t.common.delete}
          </Button>
        </>
      }
    >
      {confirmText !== undefined ? (
        <Field label={fmt(t.danger.typeToConfirm, { name: confirmText })}>
          {(id) => (
            <Input
              id={id}
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              autoComplete="off"
            />
          )}
        </Field>
      ) : null}
    </Modal>
  );
}
