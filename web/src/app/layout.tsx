import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Lead Finder",
  description: "Instagram content intelligence and lead finder (internal tool).",
  robots: { index: false, follow: false },
};

// System fonts only: no build-time font download and no third-party requests.
export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full">{children}</body>
    </html>
  );
}
