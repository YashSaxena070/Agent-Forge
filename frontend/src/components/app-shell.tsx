"use client";

import clsx from "clsx";
import { AnimatePresence, motion } from "framer-motion";
import { Activity, LayoutGrid, LogOut, Menu, Settings, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useWorkspace } from "@/lib/workspace";
import { Wordmark } from "./brand";
import { Alert, Spinner } from "./ui";

const NAV = [
  { href: "/dashboard", label: "Apps", icon: LayoutGrid },
  { href: "/apps/new", label: "New app", icon: Sparkles },
  { href: "/monitoring", label: "Monitoring", icon: Activity },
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
            className={clsx("relative flex items-center gap-3 rounded-full px-3.5 py-2.5 text-sm transition-colors", active ? "text-steel-100" : "text-steel-400 hover:bg-white/[0.04] hover:text-steel-100")}
          >
            {active && (
              <motion.span layoutId="nav-active" className="absolute inset-0 rounded-full border border-white/[0.08] bg-white/[0.07]" transition={{ type: "spring", stiffness: 400, damping: 32 }}>
                <span className="absolute right-3 top-1/2 h-1.5 w-1.5 -translate-y-1/2 rounded-[2px] bg-molten shadow-[0_0_10px_rgba(180,160,255,0.9)]" />
              </motion.span>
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
      <div className="m-3 rounded-2xl border border-white/[0.07] bg-white/[0.02] p-3">
        <div className="flex items-center gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full border border-white/10 bg-spark/15 text-base font-medium text-molten">
            {(me?.fullName ?? "?").charAt(0).toUpperCase()}
          </span>
          <div className="min-w-0">
            <div className="truncate text-sm font-medium">{me?.fullName ?? "Loading"}</div>
            <div className="truncate text-xs text-steel-400">{me?.email}</div>
          </div>
        </div>
        <button onClick={logout} className="mt-3 flex w-full items-center justify-center gap-2 rounded-full py-1.5 text-xs text-steel-400 transition hover:bg-white/[0.06] hover:text-steel-100">
          <LogOut className="h-3.5 w-3.5" /> Sign out
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 border-r hairline bg-steel-950 md:block">{sidebar()}</aside>

      <AnimatePresence>
        {open && (
          <>
            <motion.div key="scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setOpen(false)} className="fixed inset-0 z-40 bg-black/60 md:hidden" />
            <motion.aside key="drawer" initial={{ x: "-100%" }} animate={{ x: 0 }} exit={{ x: "-100%" }} transition={{ type: "spring", stiffness: 320, damping: 34 }} className="fixed inset-y-0 left-0 z-50 w-72 border-r hairline bg-steel-950 md:hidden">
              <button onClick={() => setOpen(false)} className="absolute right-3 top-6 rounded-full p-2 text-steel-300 hover:bg-white/[0.06]" aria-label="Close menu">
                <X className="h-5 w-5" />
              </button>
              {sidebar(() => setOpen(false))}
            </motion.aside>
          </>
        )}
      </AnimatePresence>

      <div className="relative flex min-w-0 flex-1 flex-col">
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-[420px] bg-dots opacity-50 [mask-image:radial-gradient(70%_100%_at_70%_0%,black,transparent)]" />
        <div aria-hidden className="pointer-events-none absolute -top-40 right-0 h-[420px] w-[620px] rounded-full bg-spark/[0.09] blur-[120px]" />
        <header className="sticky top-0 z-30 flex items-center justify-between border-b hairline bg-steel-950/80 px-4 py-3 backdrop-blur-xl md:hidden">
          <Wordmark href="/dashboard" />
          <button onClick={() => setOpen(true)} className="rounded-full p-2 text-steel-200 hover:bg-white/[0.06]" aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
        </header>
        <main className="relative mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 lg:px-10 lg:py-12">
          {error ? <Alert>{error}</Alert> : org ? children : <div className="grid place-items-center py-32"><Spinner className="h-7 w-7" /></div>}
        </main>
      </div>
    </div>
  );
}
