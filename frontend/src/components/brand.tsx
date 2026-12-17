import clsx from "clsx";
import Link from "next/link";
import { useId } from "react";

/** The spark, as pixels: the same eight-armed voxel spark the landing page renders in 3D. */
const SPARK = [
  "...X...",
  ".X.X.X.",
  "..XXX..",
  "XXXXXXX",
  "..XXX..",
  ".X.X.X.",
  "...X...",
];

export function Mark({ className, framed = true }: { className?: string; framed?: boolean }) {
  const cell = 3.3;
  const offset = (32 - cell * 7) / 2;
  // Unique per instance: the page often renders a second, hidden Mark (desktop sidebar on a phone), and a
  // gradient defined inside a display:none subtree paints nothing for every other Mark that points at it.
  const uid = useId().replace(/:/g, "");
  const spark = `af-spark-${uid}`;
  const core = `af-core-${uid}`;
  return (
    <svg viewBox="0 0 32 32" className={clsx("h-8 w-8", className)} aria-hidden>
      <defs>
        <linearGradient id={spark} x1="0" x2="1" y1="0" y2="1">
          <stop offset="0" stopColor="#ece6ff" />
          <stop offset="0.45" stopColor="#9d84ff" />
          <stop offset="0.8" stopColor="#7c5cff" />
          <stop offset="1" stopColor="#ff8a3d" />
        </linearGradient>
        <radialGradient id={core} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor="#ffd2b0" />
          <stop offset="1" stopColor="#ffd2b0" stopOpacity="0" />
        </radialGradient>
      </defs>
      {framed && <rect x="0.5" y="0.5" width="31" height="31" rx="9" fill="#0c0c0f" stroke="rgba(255,255,255,0.1)" />}
      <g fill={`url(#${spark})`}>
        {SPARK.flatMap((row, y) =>
          row.split("").map((c, x) =>
            c === "X" ? <rect key={`${x}-${y}`} x={offset + x * cell + 0.25} y={offset + y * cell + 0.25} width={cell - 0.5} height={cell - 0.5} rx="0.6" /> : null,
          ),
        )}
      </g>
      <circle cx="16" cy="16" r="5" fill={`url(#${core})`} opacity="0.85" />
    </svg>
  );
}

export function Wordmark({ href = "/", className }: { href?: string; className?: string }) {
  return (
    <Link href={href} className={clsx("group inline-flex items-center gap-2.5", className)} aria-label="AgentForge home">
      <Mark className="transition-transform duration-500 group-hover:rotate-45" />
      <span className="text-[19px] font-medium leading-none tracking-[-0.04em] text-steel-100">agentforge</span>
    </Link>
  );
}
