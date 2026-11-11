import { useMutation } from "@tanstack/react-query";
import {
  CalendarDays,
  Ellipsis,
  FileStack,
  Gauge,
  House,
  Landmark,
  LifeBuoy,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  ReceiptText,
  RefreshCw,
  Users,
  Wallet,
  type LucideIcon,
} from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";

import { post, type Session } from "../api";
import { HelpButton, HelpProvider } from "../help/HelpPanel";
import { useSetSession } from "../session";

interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
}

const NAV: NavItem[] = [
  { to: "/", label: "Übersicht", icon: House, end: true },
  { to: "/vertraege", label: "Verträge", icon: FileStack },
  { to: "/termine", label: "Termine", icon: CalendarDays },
  { to: "/kosten", label: "Kosten", icon: Wallet },
  { to: "/steuern", label: "Steuern", icon: ReceiptText },
  { to: "/verbrauch", label: "Verbrauch", icon: Gauge },
  { to: "/stammdaten", label: "Stammdaten", icon: Users },
  { to: "/kontoabgleich", label: "Kontoabgleich", icon: Landmark },
  { to: "/wallos", label: "Wallos-Import", icon: RefreshCw },
  { to: "/hilfe", label: "Hilfe", icon: LifeBuoy },
];

// Phone: the first four entries sit in the bottom bar, the rest behind "Mehr".
const PRIMARY = NAV.slice(0, 4);
const SECONDARY = NAV.slice(4);

const COLLAPSED_KEY = "kontor.sidebar.collapsed";

function readCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSED_KEY) === "1";
  } catch {
    return false;
  }
}

function Logo({ withName = true }: { withName?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <img src="/favicon.svg" alt="" className="h-8 w-8 shrink-0" />
      {withName && <span className="text-[17px] font-semibold tracking-tight">Kontor</span>}
    </div>
  );
}

export function Layout({ session, children }: { session: Session; children: ReactNode }) {
  const setSession = useSetSession();
  const [collapsed, setCollapsed] = useState(readCollapsed);
  const [moreOpen, setMoreOpen] = useState(false);
  const { pathname } = useLocation();

  // A new page starts at the top, not at the scroll position of the previous one.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  const logout = useMutation({
    mutationFn: () => post("/auth/logout"),
    onSettled: () => setSession(null),
  });

  useEffect(() => {
    try {
      localStorage.setItem(COLLAPSED_KEY, collapsed ? "1" : "0");
    } catch {
      /* storage unavailable: keep the state for this visit only */
    }
  }, [collapsed]);

  const initials = session.user.name
    .split(/\s+/)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <div className="min-h-dvh overflow-x-clip md:flex">
      {/* Sidebar (tablet and desktop) */}
      <aside
        className={`sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-line bg-surface transition-[width] duration-200 md:flex ${
          collapsed ? "w-[76px]" : "w-64"
        }`}
      >
        <div className={`flex h-16 items-center ${collapsed ? "justify-center" : "px-5"}`}>
          <Logo withName={!collapsed} />
        </div>

        <nav className="flex-1 space-y-1 px-3 py-2" aria-label="Hauptnavigation">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={collapsed ? item.label : undefined}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-[var(--radius-control)] px-3 py-2.5 text-[15px] transition-colors ${
                  collapsed ? "justify-center" : ""
                } ${
                  isActive
                    ? "bg-accent-soft font-medium text-accent-ink"
                    : "text-muted hover:bg-canvas hover:text-ink"
                }`
              }
            >
              <item.icon className="h-[18px] w-[18px] shrink-0" strokeWidth={1.75} />
              {!collapsed && <span>{item.label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-line p-3">
          <div className={`flex items-center gap-3 px-2 py-2 ${collapsed ? "justify-center" : ""}`}>
            <span
              className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ink text-xs font-semibold text-white"
              title={session.user.name}
            >
              {initials}
            </span>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{session.user.name}</p>
                <p className="truncate text-xs text-muted">{session.user.email}</p>
              </div>
            )}
          </div>
          <div className={`mt-1 flex gap-1 ${collapsed ? "flex-col items-center" : ""}`}>
            <button
              onClick={() => logout.mutate()}
              title="Abmelden"
              className={`flex items-center gap-2 rounded-[var(--radius-control)] px-3 py-2 text-sm text-muted hover:bg-canvas hover:text-ink ${
                collapsed ? "" : "flex-1"
              }`}
            >
              <LogOut className="h-4 w-4" strokeWidth={1.75} />
              {!collapsed && "Abmelden"}
            </button>
            <button
              onClick={() => setCollapsed((c) => !c)}
              title={collapsed ? "Seitenleiste ausklappen" : "Seitenleiste einklappen"}
              aria-label={collapsed ? "Seitenleiste ausklappen" : "Seitenleiste einklappen"}
              className="rounded-[var(--radius-control)] px-3 py-2 text-muted hover:bg-canvas hover:text-ink"
            >
              {collapsed ? (
                <PanelLeftOpen className="h-4 w-4" strokeWidth={1.75} />
              ) : (
                <PanelLeftClose className="h-4 w-4" strokeWidth={1.75} />
              )}
            </button>
          </div>
        </div>
      </aside>

      {/* Top bar (phone) */}
      <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-line bg-surface/90 px-4 backdrop-blur md:hidden">
        <Logo />
        <button
          onClick={() => logout.mutate()}
          className="flex items-center gap-1.5 text-sm text-muted"
          aria-label="Abmelden"
        >
          <LogOut className="h-4 w-4" strokeWidth={1.75} />
        </button>
      </header>

      <main className="min-w-0 flex-1 px-4 pt-6 pb-28 md:px-10 md:pt-10 md:pb-12">
        <div className="mx-auto max-w-6xl">
          <HelpProvider>{children}</HelpProvider>
        </div>
      </main>

      {/* Bottom navigation (phone) */}
      {moreOpen && (
        <div className="fixed inset-0 z-20 bg-ink/10 md:hidden" onClick={() => setMoreOpen(false)}>
          <div
            className="absolute right-3 bottom-[76px] w-60 rounded-[var(--radius-panel)] border border-line bg-surface p-2 shadow-[0_12px_32px_-12px_rgba(22,35,43,0.35)]"
            onClick={(e) => e.stopPropagation()}
          >
            {SECONDARY.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMoreOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-[var(--radius-control)] px-3 py-2.5 text-[15px] ${
                    isActive ? "bg-accent-soft font-medium text-accent-ink" : "text-ink"
                  }`
                }
              >
                <item.icon className="h-[18px] w-[18px]" strokeWidth={1.75} />
                {item.label}
              </NavLink>
            ))}
          </div>
        </div>
      )}
      <nav
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
        aria-label="Hauptnavigation"
      >
        {PRIMARY.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            onClick={() => setMoreOpen(false)}
            className={({ isActive }) =>
              `flex flex-col items-center gap-1 py-2.5 text-[11px] ${
                isActive ? "font-medium text-accent-ink" : "text-muted"
              }`
            }
          >
            <item.icon className="h-5 w-5" strokeWidth={1.75} />
            {item.label}
          </NavLink>
        ))}
        <button
          onClick={() => setMoreOpen((v) => !v)}
          aria-expanded={moreOpen}
          className={`flex flex-col items-center gap-1 py-2.5 text-[11px] ${moreOpen ? "text-accent-ink" : "text-muted"}`}
        >
          <Ellipsis className="h-5 w-5" strokeWidth={1.75} />
          Mehr
        </button>
      </nav>
    </div>
  );
}

export function PageTitle({
  children,
  description,
  action,
}: {
  children: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[28px] leading-tight font-semibold tracking-tight md:text-[32px]">
          <span>{children}</span>
          <HelpButton />
        </h1>
        {description && <p className="mt-1.5 max-w-2xl text-[15px] text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function Card({
  title,
  description,
  action,
  children,
  className = "",
}: {
  title?: string;
  description?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`min-w-0 rounded-[var(--radius-panel)] border border-line bg-surface p-5 md:p-6 ${className}`}
    >
      {(title || action) && (
        <div className="mb-5 flex items-start justify-between gap-4">
          <div>
            {title && <h2 className="text-[17px] font-semibold tracking-tight">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
