/**
 * App shell: responsive sidebar (desktop) / top bar + scrollable nav
 * (mobile), guest-or-account identity, and a live Gemini availability
 * pill derived from /api/health. Navigation is plain buttons with
 * aria-current, fully keyboard-operable.
 */

import {
  ClipboardCheck, Compass, FileOutput, FileText, FolderOpen,
  GitCompareArrows, Hash, LayoutDashboard, LogIn, LogOut, ScanSearch,
  Settings as SettingsIcon, Sparkles, Users,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { geminiStatusFromHealth } from "@/lib/source";
import { cn } from "@/lib/utils";

export const NAV_ITEMS = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "projects", label: "Projects", icon: FolderOpen },
  { key: "analysis", label: "Analysis", icon: ScanSearch },
  { key: "discovery", label: "Discovery", icon: Compass },
  { key: "proposal", label: "Proposal", icon: FileText },
  { key: "boardroom", label: "Boardroom", icon: Users },
  { key: "change", label: "Change", icon: GitCompareArrows },
  { key: "quality", label: "Quality", icon: ClipboardCheck },
  { key: "ledger", label: "Ledger", icon: Hash },
  { key: "reports", label: "Reports", icon: FileOutput },
  { key: "settings", label: "Settings", icon: SettingsIcon },
];

function BrandMark() {
  return (
    <span className="grid h-[26px] w-[26px] shrink-0 grid-cols-2 gap-[3px]" aria-hidden="true">
      <i className="rounded-md bg-brand" />
      <i className="rounded-md bg-confirmed" />
      <i className="rounded-md bg-unclear" />
      <i className="rounded-md bg-[#e8e8f0]" />
    </span>
  );
}

export function GeminiPill({ health, healthError }) {
  const status = healthError
    ? { state: "unknown", label: "Backend unreachable" }
    : geminiStatusFromHealth(health);
  return (
    <span
      role="status"
      title={
        status.state === "live"
          ? "The API reports Gemini is configured; AI outputs are labelled with their source."
          : status.state === "off"
            ? "Gemini is not configured on the backend, so deterministic fallback output is used and labelled as such."
            : "Gemini availability could not be confirmed from /api/health."
      }
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-[3px] text-[0.72rem] font-extrabold uppercase tracking-[0.06em]",
        status.state === "live" && "border-confirmed/50 bg-confirmed/10 text-confirmed",
        status.state === "off" && "border-unclear/50 bg-unclear/[0.08] text-unclear",
        status.state === "unknown" && "border-white/20 text-muted-foreground"
      )}
    >
      <Sparkles className="size-3.5" aria-hidden="true" />
      <span className="max-sm:sr-only">{status.label}</span>
      <span className="sm:hidden">
        {status.state === "live" ? "Gemini live" : status.state === "off" ? "Fallback" : "Gemini ?"}
      </span>
    </span>
  );
}

function NavList({ view, onNavigate, orientation }) {
  return (
    <ul className={cn(orientation === "vertical" ? "grid gap-1" : "flex gap-1 overflow-x-auto pb-1")}>
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = view === item.key;
        return (
          <li key={item.key} className={orientation === "horizontal" ? "shrink-0" : undefined}>
            <button
              type="button"
              onClick={() => onNavigate(item.key)}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex w-full items-center gap-2.5 rounded-full px-3.5 py-2 text-left text-[0.92rem] font-semibold transition-colors",
                active
                  ? "bg-brand/15 text-foreground ring-1 ring-inset ring-brand/50"
                  : "text-muted-foreground hover:bg-white/[0.05] hover:text-foreground"
              )}
            >
              <Icon className="size-4 shrink-0" aria-hidden="true" />
              {item.label}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export default function AppShell({
  view,
  onNavigate,
  user,
  health,
  healthError,
  onSignIn,
  onSignOut,
  currentProjectTitle,
  children,
}) {
  const identity = user
    ? user.name || user.email || "Signed in"
    : "Guest mode";
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <a href="#main-content" className="skip-link">Skip to main content</a>

      {/* Sidebar (desktop) */}
      <aside className="no-print sticky top-0 hidden h-screen flex-col border-r border-white/[0.08] bg-ink2/80 px-4 py-5 backdrop-blur lg:flex">
        <button
          type="button"
          onClick={() => onNavigate("analysis")}
          aria-label="BriefBuddy home — analysis"
          className="mb-6 flex items-center gap-2.5 px-2 text-[1.1rem] font-bold tracking-[-0.02em]"
        >
          <BrandMark />
          <span>BriefBuddy</span>
        </button>
        <nav aria-label="Primary" className="min-h-0 flex-1 overflow-y-auto">
          <NavList view={view} onNavigate={onNavigate} orientation="vertical" />
        </nav>
        <div className="mt-4 grid gap-2.5 border-t border-white/[0.08] px-2 pt-4">
          <GeminiPill health={health} healthError={healthError} />
          {currentProjectTitle && (
            <p className="truncate text-[0.82rem] text-faint" title={currentProjectTitle}>
              Project: <span className="text-muted-foreground">{currentProjectTitle}</span>
            </p>
          )}
          <p className="truncate text-[0.85rem] text-muted-foreground" title={identity}>
            {identity}
            {user?._unverified ? " (unverified — auth API unreachable)" : ""}
          </p>
          {user ? (
            <Button variant="ghost" size="sm" onClick={onSignOut}>
              <LogOut /> Sign out
            </Button>
          ) : (
            <Button variant="ghost" size="sm" onClick={onSignIn}>
              <LogIn /> Sign in (optional)
            </Button>
          )}
        </div>
      </aside>

      <div className="min-w-0">
        {/* Top bar (mobile / tablet) */}
        <header className="no-print sticky top-0 z-20 border-b border-white/[0.08] bg-ink/[0.78] px-4 py-3 backdrop-blur-[14px] lg:hidden">
          <div className="flex items-center justify-between gap-2">
            <button
              type="button"
              onClick={() => onNavigate("analysis")}
              aria-label="BriefBuddy home — analysis"
              className="flex items-center gap-2.5 text-[1.05rem] font-bold tracking-[-0.02em]"
            >
              <BrandMark />
              <span>BriefBuddy</span>
            </button>
            <div className="flex items-center gap-2">
              <GeminiPill health={health} healthError={healthError} />
              {user ? (
                <Button variant="ghost" size="sm" onClick={onSignOut} aria-label="Sign out">
                  <LogOut /> <span className="max-sm:sr-only">Sign out</span>
                </Button>
              ) : (
                <Button variant="ghost" size="sm" onClick={onSignIn}>
                  <LogIn /> Sign in
                </Button>
              )}
            </div>
          </div>
          <nav aria-label="Primary" className="mt-2.5">
            <NavList view={view} onNavigate={onNavigate} orientation="horizontal" />
          </nav>
        </header>

        <main id="main-content" className="mx-auto w-full max-w-[1120px] px-5 pb-16 pt-8 max-sm:px-3.5 max-sm:pt-5">
          {children}
        </main>

        <footer className="no-print border-t border-white/[0.08] px-5 py-[26px] text-center text-[0.88rem] text-faint">
          <p>
            BriefBuddy — evidence-backed project briefs. React + Vite + Tailwind
            CSS + shadcn/ui frontend · FastAPI backend · LangGraph + Gemini
            agents · MongoDB · Redis · WebSockets · ReportLab PDF. AI output is
            labelled Gemini or deterministic fallback, wherever it appears.
          </p>
        </footer>
      </div>
    </div>
  );
}
