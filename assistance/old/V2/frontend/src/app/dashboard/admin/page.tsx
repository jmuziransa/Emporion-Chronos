"use client";

import { AdminView } from "@/components/emporion/AdminView";
import { useSession } from "@/lib/store";

export default function AdminPage() {
  const user = useSession((s) => s.user);
  if (user && user.role !== "admin") {
    return (
      <div className="rounded-xl border border-border bg-card/60 p-8 text-center text-sm text-muted-foreground">
        Admin area — administrator role required.
      </div>
    );
  }
  return <AdminView />;
}
