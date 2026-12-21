import { cn } from "../../lib/utils";

const tones = [
  "bg-[#e8f0ff] text-[#0047b3] ring-[#0066ff]/15 dark:bg-[#0066ff]/15 dark:text-[#8db8ff]",
  "bg-[#e6f6f4] text-[#0f766e] ring-teal-600/15 dark:bg-teal-400/10 dark:text-teal-300",
  "bg-[#fdf0e6] text-[#b45309] ring-amber-600/15 dark:bg-amber-400/10 dark:text-amber-300",
  "bg-[#f1ecfd] text-[#6d28d9] ring-violet-600/15 dark:bg-violet-400/10 dark:text-violet-300",
  "bg-[#fde9ee] text-[#be123c] ring-rose-600/15 dark:bg-rose-400/10 dark:text-rose-300",
  "bg-[#eef2f6] text-[#334155] ring-slate-600/15 dark:bg-slate-400/10 dark:text-slate-300",
];

/** Monogram tile for an agent: stable colour per name, first letter(s) of the name. */
export function AgentGlyph({
  name,
  size = "md",
}: {
  name: string;
  size?: "sm" | "md" | "lg";
}) {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  const words = name.trim().split(/\s+/).filter(Boolean);
  const letters =
    (words.length > 1
      ? (words[0]?.[0] ?? "") + (words[1]?.[0] ?? "")
      : name.trim().slice(0, 2)) || "?";
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center justify-center font-semibold uppercase ring-1 ring-inset",
        tones[hash % tones.length],
        size === "lg" && "size-11 rounded-[10px] text-[15px]",
        size === "md" && "size-8 rounded-[8px] text-[12px]",
        size === "sm" && "size-6 rounded-[6px] text-[10px]",
      )}
      aria-hidden="true"
    >
      {letters}
    </span>
  );
}
