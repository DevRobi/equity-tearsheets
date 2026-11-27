import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { TopNav } from "@/components/TopNav";
import { AlertsWatcher } from "@/components/AlertsWatcher";
import { DemoRuntime } from "@/components/DemoRuntime";

const sans = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "DevenIQ — Equity sheets for long-term investors",
  description:
    "Investment research software with equity sheets, fundamental data, market data, and comparison tables for long-term investors.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`dark ${sans.variable} ${mono.variable}`}>
      <body className="min-h-screen font-sans">
        <DemoRuntime />
        <AlertsWatcher />
        <TopNav />
        <main className="mx-auto max-w-[1400px] px-6 pb-24 pt-10">
          {children}
        </main>
      </body>
    </html>
  );
}
