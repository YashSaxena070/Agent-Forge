"use client";

import { RotateCcw } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { Wordmark } from "@/components/brand";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <main className="relative grid min-h-[100svh] place-items-center overflow-hidden bg-steel-950 px-6">
      <div className="bg-dots pointer-events-none absolute inset-0 opacity-60 [mask-image:radial-gradient(55%_50%_at_50%_50%,black,transparent)]" />
      <div className="pointer-events-none absolute left-1/2 top-1/2 h-[380px] w-[380px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-ember/15 blur-[120px]" />
      <div className="absolute left-6 top-6 sm:left-10 sm:top-8">
        <Wordmark />
      </div>

      <div className="relative max-w-xl text-center">
        <p className="eyebrow">[ something broke ]</p>
        <h1 className="display mt-4 text-[clamp(2.6rem,7vw,4.5rem)]">
          This page hit <span className="text-steel-400">a snag</span>
        </h1>
        <p className="mx-auto mt-4 max-w-md font-mono text-sm lowercase text-steel-300">
          an unexpected error stopped it from loading. try again, or go back to your apps.
        </p>
        {error.digest && <p className="mt-3 font-mono text-xs text-steel-400">ref {error.digest}</p>}
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <button
            type="button"
            onClick={reset}
            className="inline-flex h-12 items-center gap-2 rounded-full bg-white px-6 text-[15px] font-medium text-steel-950 shadow-pill transition hover:bg-whitehot"
          >
            <RotateCcw className="h-4 w-4" />
            Try again
          </button>
          <Link
            href="/dashboard"
            className="inline-flex h-12 items-center rounded-full border border-white/10 bg-white/[0.03] px-6 text-[15px] text-steel-200 transition hover:border-white/25 hover:text-steel-100"
          >
            Your apps
          </Link>
        </div>
      </div>
    </main>
  );
}
