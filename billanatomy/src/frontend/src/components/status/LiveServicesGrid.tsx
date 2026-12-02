"use client";

import { ServiceStatusBadge } from "@/components/status/StatusBadges";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { formatINR } from "@/lib/utils";
import type { ServiceLiveStatus } from "@/types";

interface LiveServicesGridProps {
  services?: ServiceLiveStatus[];
  isLoading?: boolean;
  compact?: boolean;
}

export function LiveServicesGrid({
  services,
  isLoading = false,
  compact = false,
}: LiveServicesGridProps) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, idx) => (
          <Skeleton key={idx} className="h-24 w-full rounded-xl" />
        ))}
      </div>
    );
  }

  if (!services || services.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No service catalog entries reported by backend.
      </p>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {services.map((service) => (
        <div
          key={service.id}
          className="flex flex-col justify-between rounded-xl border border-border bg-background p-4"
        >
          <div className="flex items-start justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <span
                className="h-3 w-3 shrink-0 rounded-full border border-black/10"
                style={{ backgroundColor: service.color }}
              />
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-foreground">
                  {service.label}
                </p>
                <p className="truncate text-xs text-muted-foreground">
                  {service.vertical_label} · Wave {service.rollout_wave}
                </p>
              </div>
            </div>
            <ServiceStatusBadge status={service.operational_status} />
          </div>

          {!compact && (
            <p className="mt-2 text-xs text-muted-foreground">
              {service.status_reason}
            </p>
          )}

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2.5 text-xs text-muted-foreground">
            <div className="flex items-center gap-1.5">
              <Badge variant="secondary" className="h-5 text-[11px] font-normal">
                Parser: {service.parser_ready ? "Ready" : "Pending"}
              </Badge>
              {!compact && (
                <Badge variant="secondary" className="h-5 text-[11px] font-normal">
                  Senders: {service.known_senders_count}
                </Badge>
              )}
            </div>
            <span className="font-medium text-foreground">
              {service.bill_count === null
                ? "DB offline"
                : `${service.bill_count} bills · ${formatINR(service.total_spend ?? 0)}`}
            </span>
          </div>
        </div>
      ))}
    </div>
  );
}
