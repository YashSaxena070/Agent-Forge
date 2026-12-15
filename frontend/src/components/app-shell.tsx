"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Flame, LayoutGrid, LogOut, Menu, Settings, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useWorkspace } from "@/lib/workspace";
import { Wordmark } from "./brand";
import { Alert, Spinner } from "./ui";

const NAV = [
  { href: "/dashboard", label: "Apps", icon: LayoutGrid },
  { href: "/apps/new", label: "New app", icon: Flame },
  { href: "/settings", label: "Settings", icon: Settings },
];

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <nav className="space-y-1">
      {NAV.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || (href !== "/dashboard" && pathname.startsWith(href)) || (href === "/dashboard" && pathname.startsWith("/runs"));
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            className={clsx("relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition-colors", active ? "text-steel-950" : "text-steel-300 hover:bg-steel-800 hover:text-steel-100")}
          >
            {active && (
              <motion.span layoutId="nav-active" className="absolute inset-0 rounded-xl bg-molten shadow-glow" transition={{ type: "spring", stiffness: 400, damping: 32 }} />
            )}
            <Icon className="relative h-4 w-4" />
            <span className="relative">{label}</span>
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { me, org, orgs, setOrgId, error } = useWorkspace();
  const [open, setOpen] = useState(false);

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST" });
    window.location.href = "/login";
  }

  const sidebar = (onNavigate?: () => void) => (
    <div className="flex h-full flex-col">
      <div className="px-5 py-6">
        <Wordmark href="/dashboard" />
      </div>
      {orgs.length > 1 && (
        <div className="px-4 pb-4">
          <label className="label text-xs" htmlFor="org">Workspace</label>
          <select id="org" className="input" value={org?.id ?? ""} onChange={(e) => setOrgId(e.target.value)}>
            {orgs.map((o) => (
              <option key={o.id} value={o.id}>{o.name}</option>
            ))}
          </select>
        </div>
      )}
      <div className="flex-1 px-3">
        <NavLinks onNavigate={onNavigate} />
      </div>
      <div className="m-3 rounded-2xl border border-steel-700 bg-steel-850/70 p-3">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-steel-700 font-display text-lg font-bold text-molten">
            {(me?.fullName ?? "?").charAt(0).toUpperCase()}
          </span>
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold">{me?.fullName ?? "Loading"}</div>
            <div className="truncate text-xs text-steel-400">{me?.email}</div>
          </div>
        </div>
        <button onClick={logout} className="mt-3 flex w-full items-center justify-center gap-2 rounded-lg py-1.5 text-xs font-semibold text-steel-300 transition hover:bg-steel-700 hover:text-steel-100">
          <LogOut className="h-3.5 w-3.5" /> Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-r hairline bg-steel-950/50 backdrop-blur md:block">{sidebar()}</aside>

      <AnimatePresence>
        {open && (
          <>
            <motion.div key="scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)} className="fixed inset-0 z-40 bg-black/60 md:hidden" />
            <motion.aside key="drawer" initial={{ x: "-100%" }} animate={{ x: 0 }} exit={{ x: "-100%" }} transition={{ type: "spring", stiffness: 320, damping: 34 }} className="fixed inset-y-0 left-0 z-50 w-72 border-r hairline bg-steel-950 md:hidden">
              <button onClick={() => setOpen(false)} className="absolute right-3 top-6 rounded-lg p-2 text-steel-300 hover:bg-steel-800" aria-label="Close menu">
                <X className="h-5 w-5" />
              </button>
              {sidebar(() => setOpen(false))}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b hairline bg-steel-900/80 px-4 py-3 backdrop-blur md:hidden">
          <Wordmark href="/dashboard" />
          <button onClick={() => setOpen(true)} className="rounded-lg p-2 text-steel-200 hover:bg-steel-800" aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 lg:px-10 lg:py-10">
          {error ? <Alert>{error}</Alert> : org ? children : <div className="grid place-items-center py-32"><Spinner className="h-7 w-7" /></div>}
        </main>
      </div>
    </div>
  );
}
