// TODO: Re-enable superadmin role guard once auth is connected
// import { redirect } from "next/navigation";
// import { getServerSession } from "@/lib/auth/session";
// import { hasRole } from "@/lib/auth/permissions";

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // TODO: Protect with superadmin role check
  // const session = await getServerSession();
  // if (!session || !hasRole(session.roles, "superadmin")) {
  //   redirect("/login");
  // }

  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div className="flex h-14 items-center px-6">
          <h2 className="text-lg font-semibold">Admin Console</h2>
          <nav className="ml-8 flex items-center gap-4 text-sm">
            <a
              href="/admin/system"
              className="text-muted-foreground hover:text-foreground transition-colors"
            >
              System
            </a>
            <a
              href="/admin/tenants"
              className="text-muted-foreground hover:text-foreground transition-colors"
            >
              Tenants
            </a>
            <a
              href="/admin/audit"
              className="text-muted-foreground hover:text-foreground transition-colors"
            >
              Audit
            </a>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-6 py-6">{children}</main>
    </div>
  );
}
