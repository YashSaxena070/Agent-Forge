import { AppShell } from "@/components/app-shell";
import { ToastProvider } from "@/components/toast";
import { WorkspaceProvider } from "@/lib/workspace";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <WorkspaceProvider>
      <ToastProvider>
        <AppShell>{children}</AppShell>
      </ToastProvider>
    </WorkspaceProvider>
  );
}
