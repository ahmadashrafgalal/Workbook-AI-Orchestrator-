import { cn } from "../../lib/utils";

/** Brand wordmark — swaps to the dark-surface variant automatically. */
export function Logo({
  className,
  forceDark,
}: {
  className?: string;
  forceDark?: boolean;
}) {
  if (forceDark) {
    return (
      <img
        src="/brand/workbook-logo-dark.png"
        alt="Workbook"
        className={cn("h-7 w-auto", className)}
      />
    );
  }
  return (
    <>
      <img
        src="/brand/workbook-logo.png"
        alt="Workbook"
        className={cn("h-7 w-auto dark:hidden", className)}
      />
      <img
        src="/brand/workbook-logo-dark.png"
        alt="Workbook"
        className={cn("hidden h-7 w-auto dark:block", className)}
      />
    </>
  );
}

export function LogoMark({ className }: { className?: string }) {
  return (
    <img
      src="/brand/workbook-icon.png"
      alt=""
      aria-hidden="true"
      className={cn("size-8", className)}
    />
  );
}
