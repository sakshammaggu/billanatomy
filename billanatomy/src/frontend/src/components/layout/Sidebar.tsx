"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Car,
  ChevronLeft,
  ChevronRight,
  CircleDollarSign,
  LayoutDashboard,
  Lightbulb,
  Plane,
  Receipt,
  Settings,
  Ticket,
  Utensils,
  Zap,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { APP_NAME, NAV_ITEMS, type NavItem } from "@/lib/constants";
import { cn } from "@/lib/utils";

const NAV_ICONS: Record<NavItem["icon"], React.ComponentType<{ className?: string }>> = {
  overview: LayoutDashboard,
  food: Utensils,
  rides: Car,
  quick_commerce: Zap,
  events: Ticket,
  travel: Plane,
  hidden_costs: CircleDollarSign,
  insights: Lightbulb,
  settings: Settings,
};

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse?: () => void;
  onNavigate?: () => void;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  onNavigate,
}: SidebarProps) {
  const pathname = usePathname();

  const primaryItems = NAV_ITEMS.filter((item) => item.section === "primary");
  const analyticsItems = NAV_ITEMS.filter((item) => item.section === "analytics");
  const systemItems = NAV_ITEMS.filter((item) => item.section === "system");

  const renderNavItem = (item: NavItem) => {
    const Icon = NAV_ICONS[item.icon];
    const isActive = pathname === item.href;
    const isReady = Boolean(item.readyInScaffold);

    const content = (
      <div
        className={cn(
          "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
          collapsed && "justify-center px-2",
          isActive
            ? "bg-accent text-accent-foreground"
            : isReady
              ? "text-muted-foreground hover:bg-muted hover:text-foreground"
              : "cursor-not-allowed text-muted-foreground/60"
        )}
      >
        <Icon className="h-4 w-4 shrink-0" />
        {!collapsed && (
          <>
            <span className="flex-1 truncate">{item.label}</span>
            {!isReady && (
              <Badge
                variant="outline"
                className="px-1.5 py-0 text-[10px] font-normal text-muted-foreground"
              >
                Soon
              </Badge>
            )}
          </>
        )}
      </div>
    );

    const element = isReady ? (
      <Link key={item.href} href={item.href} onClick={onNavigate}>
        {content}
      </Link>
    ) : (
      <div key={item.href} aria-disabled="true">
        {content}
      </div>
    );

    if (collapsed) {
      return (
        <Tooltip key={item.href}>
          <TooltipTrigger asChild>{element}</TooltipTrigger>
          <TooltipContent side="right">
            {item.label}
            {!isReady ? " (upcoming)" : ""}
          </TooltipContent>
        </Tooltip>
      );
    }

    return element;
  };

  return (
    <div className="relative flex h-full flex-col bg-sidebar text-sidebar-foreground">
      {onToggleCollapse && (
        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="outline"
              size="icon-sm"
              onClick={onToggleCollapse}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className="absolute -right-3.5 top-[18px] z-40 rounded-full border-border bg-card shadow-xs hover:bg-muted"
            >
              {collapsed ? (
                <ChevronRight className="h-3.5 w-3.5" />
              ) : (
                <ChevronLeft className="h-3.5 w-3.5" />
              )}
            </Button>
          </TooltipTrigger>
          <TooltipContent side="right">
            {collapsed ? "Expand sidebar" : "Collapse sidebar"}
          </TooltipContent>
        </Tooltip>
      )}

      <div
        className={cn(
          "flex h-16 items-center border-b border-sidebar-border px-4",
          collapsed ? "justify-center px-2" : "justify-start"
        )}
      >
        <Link
          href="/"
          className="flex items-center gap-2.5 font-semibold tracking-tight"
          onClick={onNavigate}
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Receipt className="h-4 w-4" />
          </div>
          {!collapsed && <span className="text-base">{APP_NAME}</span>}
        </Link>
      </div>

      <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-4" aria-label="Main navigation">
        <div className="space-y-1">{primaryItems.map(renderNavItem)}</div>
        <Separator />
        <div className="space-y-1">{analyticsItems.map(renderNavItem)}</div>
        <Separator />
        <div className="space-y-1">{systemItems.map(renderNavItem)}</div>
      </nav>

      <div className="border-t border-sidebar-border p-3">
        {collapsed ? (
          <div className="text-center text-[11px] font-medium text-muted-foreground">
            v0.2
          </div>
        ) : (
          <div className="rounded-lg bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
            <p className="font-medium text-foreground">Scaffold v0.2.0</p>
            <p className="mt-0.5">PR 1 · Core foundation</p>
          </div>
        )}
      </div>
    </div>
  );
}
