import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { Wordmark } from "@/components/brand";
import { DotField } from "@/components/dot-field";

export default function NotFound() {
  return (
    <main className="relative grid min-h-[100svh] place-items-center overflow-hidden bg-steel-950 px-6">
      <DotField className="opacity-70 [mask-image:radial-gradient(60%_55%_at_50%_50%,black,transparent)]" gap={18} />
      <div className="pointer-events-none absolute left-1/2 top-1/2 h-[420px] w-[420px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-spark/20 blur-[120px]" />
      <div className="absolute left-6 top-6 sm:left-10 sm:top-8">
        <Wordmark />
      </div>

      <div className="relative text-center">
        <p className="eyebrow">[ error 404 ]</p>
        <h1 className="display mt-4 text-[clamp(3rem,9vw,6rem)]">
          Off the <span className="text-steel-400">track</span>
        </h1>
        <p className="mx-auto mt-4 max-w-md font-mono text-sm lowercase text-steel-300">
          this page isn&apos;t one the crew has built. the link may be wrong, or the app was deleted.
        </p>
        <div className="mt-8 flex flex-wrap justify-center gap-3">
          <Link
            href="/dashboard"
            className="group inline-flex h-12 items-center gap-2 rounded-full bg-white px-6 text-[15px] font-medium text-steel-950 shadow-pill transition hover:bg-whitehot"
          >
            Back to your apps
            <ArrowRight className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-0.5" />
          </Link>
          <Link
            href="/apps/new"
            className="inline-flex h-12 items-center rounded-full border border-white/10 bg-white/[0.03] px-6 text-[15px] text-steel-200 transition hover:border-white/25 hover:text-steel-100"
          >
            Build something new
          </Link>
        </div>
      </div>
    </main>
  );
}
