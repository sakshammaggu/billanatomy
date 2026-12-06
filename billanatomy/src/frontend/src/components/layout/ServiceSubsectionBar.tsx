"use client";

import Link from "next/link";
import { LayoutGrid } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  VERTICAL_META,
  getServicesForVertical,
  type ServiceMeta,
} from "@/lib/constants";
import { cn } from "@/lib/utils";
import type { Vertical } from "@/types";

interface ServiceSubsectionBarProps {
  vertical: Vertical;
  /** Currently selected service ID (`undefined` or `"all"` selects the vertical overview). */
  activeService?: string;
  /** Optional interactive selection handler (when omitted, tabs navigate via Next.js Link). */
  onSelectService?: (serviceId: string | null) => void;
  /** Optional base URL override for route navigation (defaults to `VERTICAL_META[vertical].href`). */
  basePath?: string;
  className?: string;
}

export function ServiceSubsectionBar({
  vertical,
  activeService,
  onSelectService,
  basePath,
  className,
}: ServiceSubsectionBarProps) {
  const verticalMeta = VERTICAL_META[vertical];
  const services = getServicesForVertical(vertical);
  const allHref = basePath ?? verticalMeta.href;
  const isAllActive = !activeService || activeService === "all";

  const renderAllTab = () => {
    const tabClasses = cn(
      "inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
      isAllActive
        ? "bg-card text-foreground shadow-xs ring-1 ring-border"
        : "text-muted-foreground hover:bg-card/60 hover:text-foreground"
    );

    if (onSelectService) {
      return (
        <button
          type="button"
          onClick={() => onSelectService(null)}
          aria-pressed={isAllActive}
          className={tabClasses}
        >
          <LayoutGrid className="h-3.5 w-3.5" />
          <span>All {verticalMeta.label}</span>
        </button>
      );
    }

    return (
      <Link
        href={allHref}
        aria-current={isAllActive ? "page" : undefined}
        className={tabClasses}
      >
        <LayoutGrid className="h-3.5 w-3.5" />
        <span>All {verticalMeta.label}</span>
      </Link>
    );
  };

  const renderServiceTab = (service: ServiceMeta) => {
    const isSelected = activeService === service.id;
    const isComingSoon = service.status === "coming_soon";

    if (isComingSoon) {
      return (
        <Tooltip key={service.id}>
          <TooltipTrigger asChild>
            <span
              role="tab"
              aria-disabled="true"
              className="inline-flex shrink-0 cursor-not-allowed items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium text-muted-foreground/60 select-none"
            >
              <span
                className="h-2 w-2 rounded-full opacity-45"
                style={{ backgroundColor: service.color }}
                aria-hidden="true"
              />
              <span>{service.label}</span>
              <Badge
                variant="outline"
                className="h-4 px-1.5 py-0 text-[10px] font-normal text-muted-foreground"
              >
                Soon
              </Badge>
            </span>
          </TooltipTrigger>
          <TooltipContent side="bottom">
            {service.label} parser and subsection are queued for Wave{" "}
            {service.rolloutWave}.
          </TooltipContent>
        </Tooltip>
      );
    }

    const tabClasses = cn(
      "inline-flex shrink-0 items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
      isSelected
        ? "bg-card text-foreground shadow-xs ring-1 ring-border"
        : "text-muted-foreground hover:bg-card/60 hover:text-foreground"
    );

    const inner = (
      <>
        <span
          className="h-2 w-2 rounded-full border border-black/10"
          style={{ backgroundColor: service.color }}
          aria-hidden="true"
        />
        <span>{service.label}</span>
      </>
    );

    if (onSelectService) {
      return (
        <button
          key={service.id}
          type="button"
          onClick={() => onSelectService(service.id)}
          aria-pressed={isSelected}
          className={tabClasses}
        >
          {inner}
        </button>
      );
    }

    const targetHref = basePath ? `${basePath}/${service.id}` : service.href;
    return (
      <Link
        key={service.id}
        href={targetHref}
        aria-current={isSelected ? "page" : undefined}
        className={tabClasses}
      >
        {inner}
      </Link>
    );
  };

  return (
    <nav
      aria-label={`${verticalMeta.label} service subsections`}
      className={cn(
        "flex items-center gap-1 overflow-x-auto rounded-xl border border-border bg-muted/50 p-1",
        className
      )}
    >
      {renderAllTab()}
      {services.map(renderServiceTab)}
    </nav>
  );
}
