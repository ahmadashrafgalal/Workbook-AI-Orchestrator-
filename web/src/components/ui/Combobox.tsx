import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { Check, ChevronDown } from "lucide-react";
import { cn } from "../../lib/utils";
import { Spinner } from "./Spinner";

/**
 * Text input with a filterable suggestion list. The value is free text — picking
 * a suggestion simply fills it in, so custom names are always allowed.
 */
export function Combobox({
  id,
  value,
  onChange,
  options,
  placeholder,
  loading,
  emptyText,
  customLabel,
}: {
  id?: string;
  value: string;
  onChange: (value: string) => void;
  options: string[];
  placeholder?: string;
  loading?: boolean;
  emptyText?: string;
  customLabel?: (value: string) => string;
}) {
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const wrapRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const listId = useId();

  const filtered = useMemo(() => {
    const q = value.trim().toLowerCase();
    const list = q
      ? options.filter((o) => o.toLowerCase().includes(q))
      : options;
    return list.slice(0, 200);
  }, [options, value]);

  const showCustom =
    value.trim() !== "" && !options.some((o) => o === value.trim());
  const rows: Array<{ value: string; custom?: boolean }> = [
    ...filtered.map((v) => ({ value: v })),
    ...(showCustom && customLabel
      ? [{ value: value.trim(), custom: true }]
      : []),
  ];

  useEffect(() => {
    const onDoc = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node))
        setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  useEffect(() => {
    setActive(0);
  }, [value]);

  useEffect(() => {
    listRef.current
      ?.querySelector<HTMLElement>(`[data-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const choose = (v: string) => {
    onChange(v);
    setOpen(false);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(a + 1, rows.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter" && open && rows[active]) {
      e.preventDefault();
      choose(rows[active].value);
    } else if (e.key === "Escape" && open) {
      e.stopPropagation();
      e.preventDefault();
      setOpen(false);
    }
  };

  return (
    <div ref={wrapRef} className="relative">
      <input
        id={id}
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        value={value}
        placeholder={placeholder}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        className="h-9 w-full rounded-lg border border-line bg-surface ps-3 pe-9 font-mono text-[13px] text-fg outline-none placeholder:font-sans placeholder:text-subtle hover:border-line-strong focus:border-brand-500 focus:ring-4 focus:ring-(--wb-ring)"
      />
      <span className="pointer-events-none absolute end-3 top-1/2 -translate-y-1/2 text-muted">
        {loading ? (
          <Spinner className="size-4" />
        ) : (
          <ChevronDown className="size-4" />
        )}
      </span>
      {open && (rows.length > 0 || emptyText) && (
        <ul
          ref={listRef}
          id={listId}
          role="listbox"
          className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-60 animate-fade-in overflow-y-auto rounded-lg border border-line bg-surface p-1 shadow-pop"
        >
          {rows.length === 0 ? (
            <li className="px-3 py-2 text-[13px] text-muted">{emptyText}</li>
          ) : (
            rows.map((row, i) => (
              <li
                key={(row.custom ? "custom:" : "") + row.value}
                data-index={i}
                role="option"
                aria-selected={row.value === value}
                onMouseDown={(e) => {
                  e.preventDefault();
                  choose(row.value);
                }}
                onMouseEnter={() => setActive(i)}
                className={cn(
                  "flex cursor-pointer items-center justify-between gap-2 rounded-md px-2.5 py-1.5 text-[13px]",
                  i === active
                    ? "bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200"
                    : "text-fg",
                )}
              >
                <span className={cn("truncate", !row.custom && "font-mono")}>
                  {row.custom && customLabel
                    ? customLabel(row.value)
                    : row.value}
                </span>
                {row.value === value && !row.custom && (
                  <Check className="size-3.5 shrink-0" />
                )}
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}
