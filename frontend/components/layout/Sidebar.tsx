"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import {
  MessageSquare,
  BookOpen,
  Brain,
  FileText,
  BarChart3,
  Activity,
  CreditCard,
  Users,
  Shield,
  Bell,
  ScrollText,
  Smartphone,
  PanelLeftClose,
  PanelLeftOpen,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { useUiStore } from "@/stores/ui.store";

interface NavItem {
  label: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

const navItems: NavItem[] = [
  { label: "Conversations", href: "/conversations", icon: MessageSquare },
  { label: "Knowledge Base", href: "/knowledge-base", icon: BookOpen },
  { label: "AI Settings", href: "/ai-settings", icon: Brain },
  { label: "Prompts", href: "/prompts", icon: FileText },
  { label: "Analytics", href: "/analytics", icon: BarChart3 },
  { label: "Usage", href: "/usage", icon: Activity },
  { label: "Billing", href: "/billing", icon: CreditCard },
  { label: "Users", href: "/users", icon: Users },
  { label: "Roles", href: "/roles", icon: Shield },
  { label: "WhatsApp Accounts", href: "/settings/whatsapp", icon: Smartphone },
  { label: "Notifications", href: "/notifications", icon: Bell },
  { label: "Logs", href: "/logs", icon: ScrollText },
];

export function Sidebar() {
  const pathname = usePathname();
  const { sidebarCollapsed, toggleSidebar } = useUiStore();

  return (
    <aside
      data-collapsed={sidebarCollapsed}
      className={cn(
        "flex h-screen flex-col border-r border-sidebar-border bg-sidebar transition-[width] duration-200",
        sidebarCollapsed ? "w-16" : "w-64"
      )}
    >
      {/* Logo / Brand */}
      <div className="flex h-14 items-center border-b border-sidebar-border px-4">
        {!sidebarCollapsed && (
          <>
            <Image
              src="/logo-light.png"
              alt="UTL"
              width={80}
              height={32}
              className="block dark:hidden"
            />
            <Image
              src="/logo-dark.png"
              alt="UTL"
              width={80}
              height={32}
              className="hidden dark:block"
            />
          </>
        )}
        {sidebarCollapsed && (
          <>
            <Image
              src="/logo-light.png"
              alt="UTL"
              width={32}
              height={32}
              className="block dark:hidden"
            />
            <Image
              src="/logo-dark.png"
              alt="UTL"
              width={32}
              height={32}
              className="hidden dark:block"
            />
          </>
        )}
      </div>

      {/* Navigation */}
      <ScrollArea className="flex-1 px-2 py-2">
        <nav className="flex flex-col gap-1" aria-label="Main navigation">
          {navItems.map((item) => {
            const isActive =
              pathname === item.href || pathname.startsWith(item.href + "/");
            const Icon = item.icon;

            const linkContent = (
              <Link
                href={item.href}
                className={cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                  "hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
                  "focus-visible:ring-2 focus-visible:ring-sidebar-ring focus-visible:outline-none",
                  isActive
                    ? "bg-sidebar-accent text-sidebar-primary"
                    : "text-sidebar-foreground/70",
                  sidebarCollapsed && "justify-center px-2"
                )}
                aria-current={isActive ? "page" : undefined}
              >
                <Icon className="size-4 shrink-0" />
                {!sidebarCollapsed && <span>{item.label}</span>}
              </Link>
            );

            if (sidebarCollapsed) {
              return (
                <Tooltip key={item.href}>
                  <TooltipTrigger render={linkContent} />
                  <TooltipContent side="right" sideOffset={8}>
                    {item.label}
                  </TooltipContent>
                </Tooltip>
              );
            }

            return <div key={item.href}>{linkContent}</div>;
          })}
        </nav>
      </ScrollArea>

      {/* Collapse toggle */}
      <Separator />
      <div className="flex items-center justify-center p-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="text-sidebar-foreground/70 hover:text-sidebar-foreground"
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="size-4" />
          ) : (
            <PanelLeftClose className="size-4" />
          )}
        </Button>
      </div>
    </aside>
  );
}
