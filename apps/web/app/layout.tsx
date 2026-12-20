import type { Metadata } from "next";

import { AppShell } from "@/components/app-shell";
import { AskDynamismProvider } from "@/components/assistant/ask-dynamism";
import { AuthProvider } from "@/components/auth/auth-provider";
import { LanguageProvider } from "@/components/i18n/language-provider";
import { ToastProvider } from "@/components/toast";

import "./globals.css";
import "@/components/ui/gradient-ascii.css";

const UPROAR_FONTS_URL =
  "https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..900&family=JetBrains+Mono:wght@400;500;600&family=Noto+Sans+Devanagari:wght@400;500;600;700;800;900&family=Noto+Sans+Telugu:wght@400;500;600;700;800;900&family=Permanent+Marker&display=swap";

export const metadata: Metadata = {
  title: "DYNAMISM — AI Transformation Workspace",
  description:
    "Local-first AI content transformation and intelligence platform. Evidence-controlled, privacy-first, with local inference only.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="light" suppressHydrationWarning>
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link rel="stylesheet" href={UPROAR_FONTS_URL} />
      </head>
      <body>
        <LanguageProvider>
          <ToastProvider>
            <AuthProvider>
              <AskDynamismProvider>
                <AppShell>{children}</AppShell>
              </AskDynamismProvider>
            </AuthProvider>
          </ToastProvider>
        </LanguageProvider>
      </body>
    </html>
  );
}
