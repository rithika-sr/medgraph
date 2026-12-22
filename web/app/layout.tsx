import type { Metadata } from "next";
import Link from "next/link";

import { HealthIndicator } from "@/components/health-indicator";
import "./globals.css";

export const metadata: Metadata = {
  title: "MedGraph",
  description: "Synthetic medical-device field-service knowledge graph",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <header className="border-b border-neutral-200 dark:border-neutral-800">
          <div className="mx-auto flex w-full max-w-5xl items-center justify-between gap-4 px-6 py-3">
            <nav className="flex items-center gap-5 text-sm">
              <Link href="/" className="font-semibold">MedGraph</Link>
              <Link href="/search" className="text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100">
                Search
              </Link>
              <Link href="/agent" className="text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100">
                Agent
              </Link>
            </nav>
            <HealthIndicator />
          </div>
        </header>
        <div className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">{children}</div>
      </body>
    </html>
  );
}
