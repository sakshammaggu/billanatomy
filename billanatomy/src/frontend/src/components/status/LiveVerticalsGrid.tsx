"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

import { VerticalStatusBadge } from "@/components/status/StatusBadges";
import { Skeleton } from "@/components/ui/skeleton";
import { isRouteReady } from "@/lib/constants";
import { formatINR, formatRelativeTime } from "@/lib/utils";
import type { VerticalLiveStatus } from "@/types";

interface LiveVerticalsGridProps {
  verticals?: VerticalLiveStatus[];
  isLoading?: boolean;
  compact?: boolean;
}

export function LiveVerticalsGrid({
  verticals,
  isLoading = false,
  compact = false,
}: LiveVerticalsGridProps) {
  const gridClass =
    "grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4";

  if (isLoading) {
    return (
      <div className={gridClass}>
        {Array.from({ length: 8 }).map((_, idx) => (
          <Skeleton key={idx} className="h-28 w-full rounded-xl" />
        ))}
      </div>
    );
  }

  if (!verticals || verticals.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No vertical status reported by backend.
      </p>
    );
  }

  return (
    <div className={gridClass}>
      {verticals.map((vertical) => (
        <div
          key={vertical.id}
          className="flex min-w-0 flex-col justify-between rounded-xl border border-border bg-background p-4"
        >
          <div className="space-y-2">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="flex min-w-0 flex-1 items-center gap-2">
                <span
                  className="h-3 w-3 shrink-0 rounded-full"
                  style={{ backgroundColor: vertical.color }}
                />
                {isRouteReady(vertical.href) ? (
                  <Link
                    href={vertical.href}
                    className="inline-flex min-w-0 items-center gap-1 truncate text-sm font-semibold text-foreground hover:text-primary hover:underline"
                  >
                    <span className="truncate">{vertical.label}</span>
                    <ArrowUpRight className="h-3.5 w-3.5 shrink-0" />
                  </Link>
                ) : (
                  <span className="truncate text-sm font-semibold text-foreground">
                    {vertical.label}
                  </span>
                )}
              </div>
              <VerticalStatusBadge status={vertical.operational_status} />
            </div>

            {!compact && (
              <p className="text-xs leading-relaxed text-muted-foreground">
                {vertical.status_reason}
              </p>
            )}
          </div>

          <div className="mt-3 space-y-1.5 border-t border-border/60 pt-2.5 text-xs text-muted-foreground">
            <div className="flex items-center justify-between gap-2">
              <span>Bills / Spend</span>
              <span className="font-medium whitespace-nowrap text-foreground">
                {vertical.bill_count === null
                  ? "DB offline"
                  : `${vertical.bill_count} · ${formatINR(vertical.total_spend ?? 0)}`}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span>Parsers</span>
              <span className="whitespace-nowrap">
                {vertical.parsers_ready}/{vertical.total_catalog_services} ready
              </span>
            </div>
            {!compact && (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="shrink-0">Providers</span>
                  <span className="truncate text-right">
                    {vertical.active_services.length > 0
                      ? vertical.active_services.join(", ")
                      : "None active yet"}
                  </span>
                </div>
                {vertical.upcoming_services.length > 0 && (
                  <div className="flex items-center justify-between gap-2">
                    <span className="shrink-0">Upcoming</span>
                    <span className="truncate text-right">
                      {vertical.upcoming_services.join(", ")}
                    </span>
                  </div>
                )}
                {vertical.last_bill_at && (
                  <div className="flex items-center justify-between gap-2">
                    <span>Last bill</span>
                    <span>{formatRelativeTime(vertical.last_bill_at)}</span>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
