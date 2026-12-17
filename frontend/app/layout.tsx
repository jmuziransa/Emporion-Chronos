import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Emporion Chronos",
  description:
    "The honest trading terminal — the chart, the ticket, the record (Plan §35).",
  manifest: "/manifest.webmanifest",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        {/* §26.1: the PWA shell — cached for the kill switch's instant open */}
        <script
          dangerouslySetInnerHTML={{
            __html: `if ('serviceWorker' in navigator) {
              window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js'));
            }`,
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
