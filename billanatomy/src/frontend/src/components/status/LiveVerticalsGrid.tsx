"use client";

import { VerticalStatusBadge } from "@/components/status/StatusBadges";
import { Skeleton } from "@/components/ui/skeleton";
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
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {verticals.map((vertical) => (
        <div
          key={vertical.id}
          className="flex flex-col justify-between rounded-xl border border-border bg-background p-4"
        >
          <div className="space-y-2">
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="h-3 w-3 shrink-0 rounded-full"
                  style={{ backgroundColor: vertical.color }}
                />
                <span className="truncate text-sm font-semibold text-foreground">
                  {vertical.label}
                </span>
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
              <span className="font-medium text-foreground">
                {vertical.bill_count === null
                  ? "DB offline"
                  : `${vertical.bill_count} · ${formatINR(vertical.total_spend ?? 0)}`}
              </span>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span>Parsers</span>
              <span>
                {vertical.parsers_ready}/{vertical.total_catalog_services} ready
              </span>
            </div>
            {!compact && (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span>Providers</span>
                  <span className="truncate text-right">
                    {vertical.active_services.length > 0
                      ? vertical.active_services.join(", ")
                      : "None active yet"}
                  </span>
                </div>
                {vertical.upcoming_services.length > 0 && (
                  <div className="flex items-center justify-between gap-2">
                    <span>Upcoming</span>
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
