import type { Metadata } from "next";
import { UsersPageClient } from "@/features/users/components/UsersPageClient";

export const metadata: Metadata = {
  title: "Users",
};

export default function UsersPage() {
  return <UsersPageClient />;
}
