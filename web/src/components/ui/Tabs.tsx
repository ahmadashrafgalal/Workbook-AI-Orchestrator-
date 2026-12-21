import { useRef, type KeyboardEvent, type ReactNode } from "react";
import { cn } from "../../lib/utils";

export type TabItem<K extends string> = {
  key: K;
  label: ReactNode;
  icon?: ReactNode;
};

/** Underlined tab bar (page level). */
export function Tabs<K extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: TabItem<K>[];
  value: K;
  onChange: (key: K) => void;
  className?: string;
}) {
  const refs = useRef<Array<HTMLButtonElement | null>>([]);

  const onKeyDown = (e: KeyboardEvent, index: number) => {
    const rtl = document.documentElement.dir === "rtl";
    let next = -1;
    if (e.key === (rtl ? "ArrowLeft" : "ArrowRight"))
      next = (index + 1) % items.length;
    if (e.key === (rtl ? "ArrowRight" : "ArrowLeft"))
      next = (index - 1 + items.length) % items.length;
    if (next >= 0) {
      e.preventDefault();
      const item = items[next];
      if (item) onChange(item.key);
      refs.current[next]?.focus();
    }
  };

  return (
    <div
      role="tablist"
      className={cn(
        "flex gap-1 overflow-x-auto overflow-y-hidden shadow-[inset_0_-1px_0_var(--wb-line)]",
        className,
      )}
    >
      {items.map((item, i) => {
        const active = item.key === value;
        return (
          <button
            key={item.key}
            ref={(el) => {
              refs.current[i] = el;
            }}
            role="tab"
            type="button"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(item.key)}
            onKeyDown={(e) => onKeyDown(e, i)}
            className={cn(
              "relative -mb-px inline-flex items-center gap-1.5 border-b-[1.5px] px-2.5 pt-1.5 pb-2.5 text-[13px] font-medium whitespace-nowrap transition-colors outline-none focus-visible:rounded-md focus-visible:ring-[3px] focus-visible:ring-(--wb-ring) [&_svg]:size-[15px]",
              active
                ? "border-fg text-fg"
                : "border-transparent text-muted hover:text-fg",
            )}
          >
            {item.icon}
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

/** Pill-style segmented control (in-card). */
export function Segmented<K extends string>({
  items,
  value,
  onChange,
  className,
}: {
  items: TabItem<K>[];
  value: K;
  onChange: (key: K) => void;
  className?: string;
}) {
  return (
    <div
      role="tablist"
      className={cn(
        "inline-flex flex-wrap gap-0.5 rounded-[9px] bg-surface-2 p-[3px] ring-1 ring-line ring-inset",
        className,
      )}
    >
      {items.map((item) => {
        const active = item.key === value;
        return (
          <button
            key={item.key}
            role="tab"
            type="button"
            aria-selected={active}
            onClick={() => onChange(item.key)}
            className={cn(
              "inline-flex h-7 items-center gap-1.5 rounded-[7px] px-2.5 text-[12.5px] font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring) [&_svg]:size-3.5",
              active
                ? "bg-surface text-fg shadow-[0_1px_2px_rgb(0_0_0/0.08),0_0_0_1px_var(--wb-line)]"
                : "text-muted hover:text-fg",
            )}
          >
            {item.icon}
            {item.label}
          </button>
        );
      })}
    </div>
  );
}
