import { Activity, ArrowLeft, ArrowLeftRight, ClipboardCheck, GitBranch, LayoutDashboard, LogOut, Menu, Moon, PlusCircle, ScrollText, ShieldAlert, Sliders, Sun, Users as UsersIcon, FileText, X } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Logo } from "../components/Logo";
import { Badge, cn } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { useTheme } from "../hooks/useTheme";
import type { Role } from "../types";
import { label } from "../utils/format";

const NAV: { to: string; text: string; icon: typeof Menu; roles?: Role[] }[] = [
  { to: "/", text: "Dashboard", icon: LayoutDashboard },
  { to: "/applications", text: "Applications", icon: FileText, roles: ["officer", "reviewer", "compliance", "admin"] },
  { to: "/applications/new", text: "New Application", icon: PlusCircle, roles: ["officer"] },
  { to: "/transactions", text: "Transactions", icon: ArrowLeftRight, roles: ["officer", "compliance", "admin"] },
  { to: "/review", text: "Approval Center", icon: ClipboardCheck, roles: ["reviewer"] },
  { to: "/compliance", text: "Compliance Center", icon: ShieldAlert, roles: ["compliance"] },
  { to: "/audit", text: "Audit Trail", icon: ScrollText, roles: ["admin", "compliance"] },
  { to: "/risk-rules", text: "Risk Rules", icon: Sliders, roles: ["admin", "compliance"] },
  { to: "/users", text: "User Admin", icon: UsersIcon, roles: ["admin"] },
  { to: "/system", text: "System Health", icon: Activity, roles: ["admin", "maintainer"] },
  { to: "/pipeline", text: "DevSecOps Pipeline", icon: GitBranch, roles: ["maintainer"] },
];

function BackButton() {
  const nav = useNavigate();
  const loc = useLocation();
  if (loc.pathname === "/") return null;                 // nothing to go back to from the dashboard
  const canGoBack = loc.key !== "default";               // "default" = page was opened directly, no history
  return (
    <button onClick={() => (canGoBack ? nav(-1) : nav("/"))}
      className="group mb-5 inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-semibold text-slate-600 shadow-sm transition hover:border-royal-300 hover:text-royal-700 focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-royal-500/25 dark:border-white/15 dark:bg-white/5 dark:text-slate-200 dark:hover:text-white">
      <ArrowLeft className="h-4 w-4 transition-transform group-hover:-translate-x-0.5" aria-hidden />
      {canGoBack ? "Back" : "Back to dashboard"}
    </button>
  );
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const { dark, toggle } = useTheme();
  const [open, setOpen] = useState(false);
  const items = NAV.filter((n) => !n.roles || (user && n.roles.includes(user.role)));

  const sidebar = (
    <aside className="flex h-full w-64 flex-col bg-gradient-to-b from-navy-900 to-navy-950 text-slate-300">
      <div className="flex items-center justify-between px-5 py-5"><Logo light /><button className="lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-5 w-5" /></button></div>
      <nav className="flex-1 space-y-1 px-3" aria-label="Main">
        {items.map(({ to, text, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === "/" || to === "/applications"} onClick={() => setOpen(false)}
            className={({ isActive }) => cn("flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition", isActive ? "bg-royal-600/90 text-white shadow-glow" : "hover:bg-white/10 hover:text-white")}>
            <Icon className="h-[18px] w-[18px]" />{text}
          </NavLink>
        ))}
      </nav>
      <div className="m-3 rounded-2xl border border-white/10 bg-white/5 p-3.5 text-xs backdrop-blur">
        <div className="font-semibold text-white">DEMO / NON-PRODUCTION</div>
        <div className="mt-0.5 text-slate-400">Synthetic data only. Banking on Trust. Secured by Technology.</div>
      </div>
    </aside>
  );

  return (
    <div className="flex min-h-screen">
      <div className="sticky top-0 hidden h-screen lg:block">{sidebar}</div>
      {open && <div className="fixed inset-0 z-40 flex lg:hidden"><div className="animate-rise">{sidebar}</div><div className="flex-1 bg-navy-950/60" onClick={() => setOpen(false)} /></div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200/70 bg-white/80 px-4 py-3 backdrop-blur-xl dark:border-white/10 dark:bg-navy-950/80 sm:px-8">
          <button className="rounded-lg p-2 hover:bg-slate-100 dark:hover:bg-white/10 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <div className="hidden text-sm text-slate-500 lg:block">Banking on Trust. Secured by Technology.</div>
          <div className="flex items-center gap-3">
            <button onClick={toggle} aria-label="Toggle theme" className="rounded-xl p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-white/10">{dark ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}</button>
            <div className="hidden text-right sm:block"><div className="text-sm font-semibold leading-tight text-navy-900 dark:text-white">{user?.full_name}</div><Badge tone="blue">{label(user?.role)}</Badge></div>
            <button onClick={logout} aria-label="Sign out" className="rounded-xl p-2 text-slate-500 hover:bg-red-50 hover:text-red-600 dark:hover:bg-red-500/10"><LogOut className="h-5 w-5" /></button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 animate-rise px-4 py-6 sm:px-8 sm:py-8"><BackButton /><Outlet /></main>
      </div>
    </div>
  );
}
