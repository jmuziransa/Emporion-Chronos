import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Emporion Chronos",
  description:
    "The honest trading terminal — the chart, the ticket, the record (Plan §35).",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
