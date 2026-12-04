import type { Metadata } from "next";
import "./globals.css";
import AdminSidebar from "./_sidebar";

export const metadata: Metadata = {
  title: "Admin Panel - Trading Bot",
  description: "Trading bot admin panel",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark h-full">
      <body className="h-full">
        <div className="flex h-full" style={{ backgroundColor: 'var(--background)', color: 'var(--foreground)' }}>
          <AdminSidebar />
          <main className="flex-1 overflow-y-auto p-6">
            {children}
          </main>
        </div>
      </body>
    </html>
  );
}
