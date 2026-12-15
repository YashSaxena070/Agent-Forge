import clsx from "clsx";
import Link from "next/link";

/** Anvil mark with a molten spark. */
export function Mark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={clsx("h-8 w-8", className)} aria-hidden>
      <defs>
        <linearGradient id="af-molten" x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stopColor="#fff1c7" />
          <stop offset="0.35" stopColor="#ffc24b" />
          <stop offset="0.75" stopColor="#ff8a3d" />
          <stop offset="1" stopColor="#e8466b" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="#172036" />
      <path d="M6 12.5h16.5c1.6 0 3.2-.9 3.5-2.5h1c0 3.7-2.6 6-6 6.4V19h2.5v3H8.5v-3H11v-2.6C8.2 16 6 14.6 6 12.5Z" fill="#b9c1d6" />
      <path d="M19 4.5l1.1 2.6 2.6 1.1-2.6 1.1L19 11.9l-1.1-2.6-2.6-1.1 2.6-1.1L19 4.5Z" fill="url(#af-molten)" />
    </svg>
  );
}

export function Wordmark({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={clsx("group inline-flex items-center gap-2.5", className)}>
      <Mark className="transition-transform duration-300 group-hover:-rotate-6" />
      <span className="font-display text-[26px] font-extrabold leading-none tracking-tight text-steel-100">
        AgentForge
      </span>
    </Link>
  );
}
