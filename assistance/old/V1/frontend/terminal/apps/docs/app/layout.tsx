import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "MJ Trader API Documentation",
  description: "Complete API reference for the MJ Trading Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body>{children}</body>
    </html>
  );
}
