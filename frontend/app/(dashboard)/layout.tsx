import { redirect } from "next/navigation";
import { getServerSession } from "@/lib/auth/session";
import { AppShell } from "@/components/layout/AppShell";

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // TODO: Re-enable auth guard once backend is connected
  // const session = await getServerSession();
  // if (!session) {
  //   redirect("/login");
  // }

  return <AppShell>{children}</AppShell>;
}
