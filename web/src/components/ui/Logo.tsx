import { useId } from "react";
import { cn } from "../../lib/utils";

const PRODUCT = "AI Orchestrator";

/*
 * Brand system — Workbook AI Orchestrator
 *
 * The product is identified by its app icon (violet tile + five connected nodes, the
 * Workbook "W" re-drawn as an agent network) and its name. The parent "workbook"
 * wordmark sits above the name as an endorsement, so the stack reads
 * "workbook / AI Orchestrator" like the family name. Violet lives inside the icon
 * only; the name is set in the neutral foreground colour so it belongs to the UI.
 *
 * - <Logo />            sidebar / app chrome (28px icon)
 * - <Logo size="lg" />  sign-in and first-run screens (40px icon)
 * - <LogoMark />        icon only: loading screen, About card, favicon
 * Lockups never mirror in RTL.
 */

/** Node positions of the mark on a 64×64 tile (the "W" as a five-node network). */
const NODES = [
  [16, 25],
  [24, 42],
  [32, 29],
  [40, 42],
  [48, 22],
] as const;
const HUB = 2;

/** App icon: white node network on a violet tile. Scales cleanly from 16px up. */
export function LogoMark({ className }: { className?: string }) {
  const gid = useId();
  return (
    <svg
      viewBox="0 0 64 64"
      aria-hidden="true"
      focusable="false"
      className={cn("size-8 shrink-0", className)}
    >
      <defs>
        <linearGradient id={gid} x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#8C70FF" />
          <stop offset="0.55" stopColor="#6D4AFF" />
          <stop offset="1" stopColor="#5232E0" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="15" fill={`url(#${gid})`} />
      <polyline
        points={NODES.map((p) => p.join(",")).join(" ")}
        fill="none"
        stroke="#fff"
        strokeWidth="4.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {NODES.map(([cx, cy], i) => (
        <circle key={i} cx={cx} cy={cy} r={i === HUB ? 5.2 : 4.3} fill="#fff" />
      ))}
    </svg>
  );
}

/** Parent "workbook" wordmark (raster), swapping to the dark-surface variant. */
function Wordmark({ className }: { className?: string }) {
  return (
    <>
      <img src="/brand/workbook-logo.png" alt="" className={cn("block w-auto dark:hidden", className)} />
      <img src="/brand/workbook-logo-dark.png" alt="" className={cn("hidden w-auto dark:block", className)} />
    </>
  );
}

const SIZES = {
  md: { mark: "size-7", gap: "gap-2.5", wordmark: "h-[9px]", stack: "gap-[5px]", name: "text-[14px]" },
  lg: { mark: "size-10", gap: "gap-3", wordmark: "h-[11px]", stack: "gap-[7px]", name: "text-[18px]" },
} as const;

/** Product lockup: app icon + "workbook" endorsement over the product name. */
export function Logo({ size = "md", className }: { size?: keyof typeof SIZES; className?: string }) {
  const s = SIZES[size];
  return (
    <span
      dir="ltr"
      role="img"
      aria-label={`Workbook ${PRODUCT}`}
      className={cn("inline-flex items-center", s.gap, className)}
    >
      <LogoMark className={s.mark} />
      <span className={cn("flex flex-col items-start", s.stack)}>
        <Wordmark className={s.wordmark} />
        <span
          className={cn(
            "font-sans font-semibold leading-none tracking-[-0.018em] whitespace-nowrap text-fg",
            s.name,
          )}
        >
          {PRODUCT}
        </span>
      </span>
    </span>
  );
}
