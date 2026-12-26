# Workbook UI design system

Reference for anyone building screens in `web/`. The look is a calm, dense, professional tool
(think Linear / Vercel / Raycast), **not** a marketing page.

## Principles

1. **Structure with borders, not shadows.** Surfaces are flat with 1px `border-line`. Shadows only on
   floating layers (menus, dialogs, palette: `shadow-pop`).
2. **Neutral first, blue on purpose.** Greys carry the UI. Brand blue (`brand-500` #0066FF) is for the primary
   action on a screen, focus rings, selection, active nav icons and data marks. Never tinted icon tiles,
   rainbow accents, gradients (gradient only exists in the logo), glows or emoji.
3. **Dense but breathable.** Body 13.5–14px, controls 32px high (`h-8`), rows 48px, cards `rounded-[10px]`,
   controls `rounded-[8px]`. Page titles 20px semibold — no giant hero headings.
4. **Tables and lists over card grids** for collections. Cards are for grouping settings/sections.
5. **Every screen works in light + dark and LTR + RTL.** Use logical properties (`ps-`, `pe-`, `ms-`, `start-`,
   `end-`, `border-s`), `rtl:-scale-x-100` on directional icons, `dir="auto"` on user text.
6. **Quiet empty states** (`EmptyState`) with one clear action. Skeletons while loading, not spinners in the middle of the page.

## Tokens (Tailwind classes)

| Purpose | Class |
|---|---|
| App canvas (sidebar) | `bg-bg` |
| Panels, cards, inputs | `bg-surface` |
| Hover / subtle fill / table header | `bg-surface-2`, stronger `bg-surface-3` |
| Borders | `border-line`, emphasised `border-line-strong` |
| Text | `text-fg` (primary), `text-fg-2` (body), `text-muted` (secondary), `text-subtle` (hints, placeholders) |
| Accent | `bg-brand-500`, soft `bg-accent-soft` + `text-accent-fg` (selected states, links in dark mode) |
| Status | `Badge` tones `success / warning / danger / info / neutral / brand` with `dot` |

Typography: Inter (Latin) and IBM Plex Sans Arabic, self-hosted. Numbers use `tabular-nums`.
Section labels: `text-[12px] font-medium text-muted` (no uppercase tracking).

## Components (`src/components/ui`)

- `Button` — `primary` (one per view), `secondary`, `ghost`, `danger`, `danger-soft`; sizes `sm` 28px, `md` 32px, `lg` 40px. Icons are sized automatically.
- `Card`, `CardHeader` (title + muted description + actions), `CardBody`, `CardFooter` (save bar).
- `Badge` — outlined pill, `dot` for statuses.
- `Field` + `Input` / `Textarea` / `Select` / `Checkbox`.
- `Tabs` (page-level underline, active = `text-fg` with dark underline) and `Segmented` (in-card switch).
- `Modal`, `ConfirmDialog`, `Toast`, `EmptyState`, `Skeleton`, `AgentGlyph` (monogram tile), `Avatar`.
- Tables: `<table className="wb-table">` inside a `Card` with `overflow-hidden`; header row muted 12px; rows hover.
- Keyboard hints: `<kbd className="wb-kbd">⌘K</kbd>`.

## Layout

- Shell: sidebar on the canvas, content on a raised sheet with a 48px top bar showing breadcrumbs.
  Detail pages call `useCrumb(entityName)` so the bar reads `Agents › HR Assistant`.
- `⌘K` / `Ctrl K` opens the command palette (pages, agents, knowledge bases, actions).
- Page = `PageHeader` (title, one-line description, actions on the end) then sections with `space-y-6`.
- Max content width 1180px.

## Brand (`src/components/ui/Logo.tsx`)

- Product: **Workbook AI Orchestrator**, shown as the app icon (violet tile `#6D4AFF`, five connected
  nodes drawn as the Workbook "W") plus the name "AI Orchestrator", with the `workbook` wordmark above it
  as the family endorsement.
- `<Logo />` — sidebar / app chrome (28px icon, 14px name). `<Logo size="lg" />` — sign-in and setup
  (40px icon, 18px name). `<LogoMark />` — icon alone: loading screen, About card; `public/favicon.svg`
  and `public/brand/orchestrator-icon.svg` are the same drawing.
- Violet stays inside the icon; the name uses `text-fg`. Do not set the product name in colour, put a
  divider between wordmark and name, or mirror the lockup in RTL. UI accents remain brand blue.
