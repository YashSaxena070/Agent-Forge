import { Wordmark } from "@/components/brand";
import { Embers } from "@/components/embers";
import { AuthAside } from "@/components/auth-aside";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <aside className="relative hidden overflow-hidden border-r hairline bg-steel-950 lg:block">
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-2/3 bg-[radial-gradient(70%_70%_at_40%_100%,rgba(255,138,61,0.22),transparent_70%)]" />
        <Embers density={60} />
        <div className="relative z-10 flex h-full flex-col justify-between p-10">
          <Wordmark />
          <AuthAside />
        </div>
      </aside>
      <main className="flex items-center justify-center px-5 py-12">
        <div className="w-full max-w-[420px]">
          <div className="mb-10 lg:hidden">
            <Wordmark />
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
