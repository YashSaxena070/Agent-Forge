import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "AgentForge", template: "%s | AgentForge" },
  description: "Describe a small web app. A crew of AI agents plans, builds, tests and ships it, and you approve every release.",
};

export const viewport: Viewport = { themeColor: "#020203", colorScheme: "dark" };

// Every page gets a per-request CSP nonce (see middleware), so pages are rendered per request.
export const dynamic = "force-dynamic";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
