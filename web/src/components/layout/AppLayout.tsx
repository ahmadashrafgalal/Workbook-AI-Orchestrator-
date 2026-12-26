import { Fragment, Suspense, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import {
  BookOpen,
  Bot,
  BrainCircuit,
  ChevronRight,
  ChevronsUpDown,
  Languages,
  LayoutDashboard,
  Library,
  LogOut,
  Menu,
  Monitor,
  Moon,
  ScanText,
  ScrollText,
  Search,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { useI18n } from "../../i18n";
import { useAuth } from "../../context/auth";
import { useTheme, type ThemePref } from "../../context/theme";
import { cn } from "../../lib/utils";
import { Logo } from "../ui/Logo";
import { Avatar } from "../ui/PageHeader";
import { PageLoader } from "../ui/Spinner";
import { CommandPalette, isMac } from "./CommandPalette";
import { CrumbProvider, useCurrentCrumb } from "./crumbs";

type NavItem = {
  to: string;
  label: string;
  icon: typeof Bot;
  end?: boolean;
  children?: Array<{ to: string; label: string }>;
};

function useNavGroups() {
  const { t } = useI18n();
  const { can } = useAuth();
  const groups: Array<{ label: string | null; items: NavItem[] }> = [
    {
      label: null,
      items: [
        { to: "/", label: t.nav.overview, icon: LayoutDashboard, end: true },
      ],
    },
    {
      label: t.nav.build,
      items: [
        { to: "/agents", label: t.nav.agents, icon: Bot },
        { to: "/knowledge", label: t.nav.knowledge, icon: Library },
        { to: "/models", label: t.nav.models, icon: BrainCircuit },
        ...(can("documents:manage")
          ? [
              {
                to: "/documents",
                label: t.nav.documents,
                icon: ScanText,
                children: (["classification", "extraction"] as const).map(
                  (kind) => ({
                    to: `/documents?kind=${kind}`,
                    label: t.documents.kinds[kind],
                  }),
                ),
              },
            ]
          : []),
      ],
    },
    {
      label: t.nav.govern,
      items: [
        ...(can("audit:view")
          ? [{ to: "/audit", label: t.nav.audit, icon: ScrollText }]
          : []),
        { to: "/settings", label: t.nav.settings, icon: Settings },
      ],
    },
  ];
  return groups;
}

function SidebarContent({
  onNavigate,
  onSearch,
}: {
  onNavigate?: () => void;
  onSearch: () => void;
}) {
  const { t } = useI18n();
  const groups = useNavGroups();
  const { pathname, search } = useLocation();

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center px-4">
        <NavLink
          to="/"
          onClick={onNavigate}
          className="flex rounded-[8px] outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
        >
          <Logo />
        </NavLink>
      </div>

      <div className="px-3 pb-2">
        <button
          type="button"
          onClick={onSearch}
          className="flex h-8 w-full items-center gap-2 rounded-[8px] border border-line bg-surface px-2.5 text-[13px] text-subtle shadow-[0_1px_0_rgb(0_0_0/0.02)] transition-colors hover:border-line-strong hover:text-muted"
        >
          <Search className="size-3.5" />
          <span className="flex-1 text-start">{t.nav.search}</span>
          <kbd className="wb-kbd">{isMac() ? "⌘" : "Ctrl"} K</kbd>
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 pb-3" aria-label="Main">
        {groups.map((group, gi) => (
          <div key={gi} className={cn(gi > 0 && "mt-4")}>
            {group.label && (
              <p className="px-2.5 pb-1 text-[11.5px] font-medium text-subtle">
                {group.label}
              </p>
            )}
            <div className="space-y-px">
              {group.items.map(({ to, label, icon: Icon, end, children }) => (
                <Fragment key={to}>
                  <NavLink
                    to={to}
                    end={end}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      cn(
                        "group flex h-8 items-center gap-2.5 rounded-[7px] px-2.5 text-[13.5px] font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)",
                        isActive
                          ? "bg-surface text-fg shadow-[0_1px_2px_rgb(0_0_0/0.05),0_0_0_1px_var(--wb-line)] dark:bg-surface-2"
                          : "text-fg-2/85 hover:bg-surface-3/60 hover:text-fg",
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <Icon
                          className={cn(
                            "size-4 shrink-0",
                            isActive
                              ? "text-brand-500 dark:text-accent-fg"
                              : "text-muted group-hover:text-fg-2",
                          )}
                          strokeWidth={isActive ? 2.1 : 1.8}
                        />
                        {label}
                      </>
                    )}
                  </NavLink>
                  {children?.map((child) => {
                    const current = pathname + search === child.to;
                    return (
                      <Link
                        key={child.to}
                        to={child.to}
                        onClick={onNavigate}
                        aria-current={current ? "page" : undefined}
                        className={cn(
                          "flex h-7 items-center rounded-[7px] ps-9 pe-2.5 text-[13px] transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)",
                          current
                            ? "font-medium text-fg"
                            : "text-muted hover:bg-surface-3/60 hover:text-fg",
                        )}
                      >
                        {child.label}
                      </Link>
                    );
                  })}
                </Fragment>
              ))}
            </div>
          </div>
        ))}
      </nav>

      <div className="px-3 pb-1">
        <a
          href="/api/docs"
          target="_blank"
          rel="noreferrer"
          className="flex h-8 items-center gap-2.5 rounded-[7px] px-2.5 text-[13px] text-muted transition-colors hover:bg-surface-3/60 hover:text-fg"
        >
          <BookOpen className="size-4" strokeWidth={1.8} />
          {t.nav.apiDocs}
        </a>
      </div>
      <div className="p-3 pt-1">
        <UserMenu />
      </div>
    </div>
  );
}

function TopBar({ onMenu }: { onMenu: () => void }) {
  const { t } = useI18n();
  const location = useLocation();
  const crumb = useCurrentCrumb();
  const groups = useNavGroups();
  const items = groups.flatMap((g) => g.items);
  const section =
    location.pathname === "/"
      ? items[0]
      : items.find(
          (i) =>
            i.to !== "/" &&
            (location.pathname === i.to ||
              location.pathname.startsWith(i.to + "/")),
        );
  const nested = section && location.pathname !== section.to;

  return (
    <header className="sticky top-0 z-20 flex h-12 shrink-0 items-center gap-2 border-b border-line bg-surface/85 px-4 backdrop-blur-md lg:rounded-t-[12px] lg:px-6">
      <button
        type="button"
        onClick={onMenu}
        className="-ms-1.5 rounded-[7px] p-1.5 text-fg-2 hover:bg-surface-2 lg:hidden"
        aria-label={t.nav.openMenu}
      >
        <Menu className="size-[18px]" />
      </button>
      <nav
        aria-label="Breadcrumb"
        className="flex min-w-0 items-center gap-1.5 text-[13px]"
      >
        {section && (
          <>
            <section.icon className="size-3.5 shrink-0 text-muted" />
            {nested ? (
              <Link
                to={section.to}
                className="shrink-0 text-muted transition-colors hover:text-fg"
              >
                {section.label}
              </Link>
            ) : (
              <span className="font-medium text-fg">{section.label}</span>
            )}
          </>
        )}
        {nested && crumb && (
          <>
            <ChevronRight className="size-3.5 shrink-0 text-subtle rtl:-scale-x-100" />
            <span className="truncate font-medium text-fg" dir="auto">
              {crumb}
            </span>
          </>
        )}
      </nav>
    </header>
  );
}

function UserMenu() {
  const { t, lang, toggleLang } = useI18n();
  const { user, logout } = useAuth();
  const { pref, setPref } = useTheme();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node))
        setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDoc);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!user) return null;

  const themes: Array<{ key: ThemePref; label: string; icon: typeof Sun }> = [
    { key: "light", label: t.userMenu.themeLight, icon: Sun },
    { key: "dark", label: t.userMenu.themeDark, icon: Moon },
    { key: "system", label: t.userMenu.themeSystem, icon: Monitor },
  ];

  return (
    <div ref={ref} className="relative">
      {open && (
        <div
          role="menu"
          className="absolute inset-x-0 bottom-full z-30 mb-2 animate-pop-in rounded-[12px] bg-surface p-1.5 shadow-pop"
        >
          <div className="px-2.5 pt-1.5 pb-2">
            <p className="truncate text-sm font-medium text-fg">{user.name}</p>
            <p className="truncate text-[12.5px] text-muted">{user.email}</p>
          </div>
          <div className="my-1 h-px bg-line" />

          <button
            type="button"
            role="menuitem"
            onClick={toggleLang}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-sm text-fg-2 hover:bg-surface-2 hover:text-fg"
          >
            <span className="flex items-center gap-2.5">
              <Languages className="size-4 text-muted" />
              {t.userMenu.language}
            </span>
            <span className="rounded-md bg-surface-2 px-1.5 py-0.5 text-[12px] font-medium text-fg">
              {lang === "en" ? t.userMenu.english : t.userMenu.arabic}
            </span>
          </button>

          <div className="px-2.5 pt-2 pb-1 text-[12px] font-medium text-muted">
            {t.userMenu.theme}
          </div>
          <div className="mx-1.5 mb-1.5 grid grid-cols-3 gap-1 rounded-lg bg-surface-2 p-1">
            {themes.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                role="menuitemradio"
                aria-checked={pref === key}
                onClick={() => setPref(key)}
                title={label}
                className={cn(
                  "flex flex-col items-center gap-1 rounded-md py-1.5 text-[11.5px] font-medium transition-colors",
                  pref === key
                    ? "bg-surface text-fg shadow-card"
                    : "text-muted hover:text-fg",
                )}
              >
                <Icon className="size-4" />
                {label}
              </button>
            ))}
          </div>

          <div className="my-1 h-px bg-line" />
          <button
            type="button"
            role="menuitem"
            onClick={() => void logout()}
            className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-500/10"
          >
            <LogOut className="size-4 rtl:-scale-x-100" />
            {t.userMenu.logout}
          </button>
        </div>
      )}

      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex w-full items-center gap-2.5 rounded-[8px] p-1.5 text-start transition-colors outline-none hover:bg-surface-3/60 focus-visible:ring-[3px] focus-visible:ring-(--wb-ring)"
      >
        <Avatar name={user.name} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] leading-4 font-medium text-fg">
            {user.name}
          </span>
          <span className="block truncate text-[11.5px] leading-4 text-muted">
            {t.roles[user.role] ?? user.role}
          </span>
        </span>
        <ChevronsUpDown className="size-3.5 shrink-0 text-subtle" />
      </button>
    </div>
  );
}

export function AppLayout() {
  return (
    <CrumbProvider>
      <Shell />
    </CrumbProvider>
  );
}

function Shell() {
  const { t } = useI18n();
  const [drawer, setDrawer] = useState(false);
  const [palette, setPalette] = useState(false);
  const location = useLocation();

  useEffect(() => setDrawer(false), [location.pathname]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPalette((p) => !p);
      } else if (e.key === "Escape") {
        setDrawer(false);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const openSearch = () => {
    setDrawer(false);
    setPalette(true);
  };

  return (
    <div className="min-h-dvh bg-bg">
      {/* Desktop sidebar */}
      <aside className="fixed inset-y-0 start-0 z-30 hidden w-[232px] lg:block">
        <SidebarContent onSearch={openSearch} />
      </aside>

      {/* Mobile drawer */}
      <div
        className={cn(
          "fixed inset-0 z-40 lg:hidden",
          drawer ? "pointer-events-auto" : "pointer-events-none",
        )}
      >
        <div
          className={cn(
            "absolute inset-0 bg-black/30 transition-opacity duration-200",
            drawer ? "opacity-100" : "opacity-0",
          )}
          onClick={() => setDrawer(false)}
          aria-hidden="true"
        />
        <aside
          className={cn(
            "absolute inset-y-0 start-0 w-72 max-w-[85vw] border-e border-line bg-bg shadow-pop transition-transform duration-200 ease-out",
            drawer
              ? "translate-x-0"
              : "ltr:-translate-x-full rtl:translate-x-full",
          )}
          aria-hidden={!drawer}
          inert={!drawer}
        >
          <button
            type="button"
            onClick={() => setDrawer(false)}
            className="absolute end-3 top-3.5 rounded-[7px] p-1.5 text-muted hover:bg-surface-2 hover:text-fg"
            aria-label={t.nav.closeMenu}
          >
            <X className="size-[18px]" />
          </button>
          <SidebarContent
            onNavigate={() => setDrawer(false)}
            onSearch={openSearch}
          />
        </aside>
      </div>

      {/* Content sheet */}
      <div className="lg:py-2 lg:ps-[232px] lg:pe-2">
        <div className="flex min-h-dvh flex-col bg-surface lg:min-h-[calc(100dvh-16px)] lg:rounded-[12px] lg:border lg:border-line lg:shadow-[0_1px_3px_rgb(0_0_0/0.04)]">
          <TopBar onMenu={() => setDrawer(true)} />
          <main className="mx-auto w-full max-w-[1180px] flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
            <Suspense fallback={<PageLoader />}>
              <Outlet />
            </Suspense>
          </main>
        </div>
      </div>

      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  );
}
