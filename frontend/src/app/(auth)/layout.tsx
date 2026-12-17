import { Wordmark } from "@/components/brand";
import { AuthAside } from "@/components/auth-aside";
import { DotField } from "@/components/dot-field";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen bg-steel-950 lg:grid-cols-[1.1fr_1fr]">
      <aside className="relative hidden overflow-hidden border-r hairline lg:block">
        <DotField gap={18} className="[mask-image:radial-gradient(80%_70%_at_40%_62%,black,transparent)]" />
        <div aria-hidden className="pointer-events-none absolute left-[40%] top-[60%] h-[460px] w-[460px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-spark/25 blur-[120px]" />
        <div className="relative z-10 flex h-full flex-col justify-between p-10 xl:p-14">
          <Wordmark />
          <AuthAside />
        </div>
      </aside>
      <main className="relative flex items-center justify-center px-5 py-12">
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-dots opacity-40 [mask-image:radial-gradient(60%_45%_at_50%_35%,black,transparent)] lg:hidden" />
        <div className="relative w-full max-w-[400px]">
          <div className="mb-10 lg:hidden">
            <Wordmark />
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
