import type { Metadata } from "next";
import { RolesPageClient } from "@/features/roles/components/RolesPageClient";

export const metadata: Metadata = {
  title: "Roles",
};

export default function RolesPage() {
  return <RolesPageClient />;
}
