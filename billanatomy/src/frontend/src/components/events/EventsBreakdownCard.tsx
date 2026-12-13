"use client";

import {
  Film,
  Laugh,
  Layers,
  Music,
  Sparkles,
  Trophy,
  Utensils,
  X,
} from "lucide-react";

import { CostSplitStack } from "@/components/dashboard/CostSplitStack";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn, formatEventTypeLabel, formatINR } from "@/lib/utils";
import type { CostSplitItem, EventTypeStat, EventsVerticalMetrics } from "@/types";

const EVENT_TYPE_COLORS: Record<string, string> = {
  movies: "#7C3AED",
  concerts: "#DB2777",
  dining: "#0D9488",
  comedy: "#D97706",
  sports: "#2563EB",
  events: "#64748B",
};

function getEventTypeColor(eventType: string): string {
  return EVENT_TYPE_COLORS[eventType.toLowerCase()] ?? "#64748B";
}

function renderEventTypeIcon(eventType: string) {
  switch (eventType.toLowerCase()) {
    case "movies":
      return <Film className="h-3.5 w-3.5" />;
    case "concerts":
      return <Music className="h-3.5 w-3.5" />;
    case "dining":
      return <Utensils className="h-3.5 w-3.5" />;
    case "comedy":
      return <Laugh className="h-3.5 w-3.5" />;
    case "sports":
      return <Trophy className="h-3.5 w-3.5" />;
    default:
      return <Sparkles className="h-3.5 w-3.5" />;
  }
}

interface EventsBreakdownCardProps {
  spendByType?: EventTypeStat[];
  costSplit?: CostSplitItem[];
  eventsInsights?: EventsVerticalMetrics | null;
  totalDiscounts?: number;
  totalHiddenFees?: number;
  netFeeImpact?: number;
  selectedEventType?: string | null;
  onSelectEventType?: (eventType: string | null) => void;
  baseColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function EventsBreakdownCard({
  spendByType = [],
  costSplit = [],
  eventsInsights,
  totalDiscounts = 0,
  totalHiddenFees = 0,
  netFeeImpact = 0,
  selectedEventType = null,
  onSelectEventType,
  baseColor = "#7C3AED",
  isLoading = false,
  className,
}: EventsBreakdownCardProps) {
  const nonZeroTypes = spendByType.filter((item) => item.total_spend > 0);
  const fnbSpend = eventsInsights?.total_fnb_spend ?? 0;
  const fnbBookings = eventsInsights?.bookings_with_fnb_count ?? 0;

  return (
    <Card id="events-spend-by-type" className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Layers className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">Spend by category</span>
            </CardTitle>
            <CardDescription>
              Movies, concerts, dining, comedy &amp; sports — click to filter timeline
            </CardDescription>
          </div>

          {selectedEventType && onSelectEventType && (
            <Button
              type="button"
              variant="secondary"
              size="xs"
              onClick={() => onSelectEventType(null)}
              className="shrink-0 gap-1"
            >
              <span>{formatEventTypeLabel(selectedEventType)}</span>
              <X className="h-3 w-3" />
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-4 w-full rounded-full" />
            <div className="space-y-2">
              {Array.from({ length: 3 }).map((_, idx) => (
                <Skeleton key={idx} className="h-11 w-full rounded-lg" />
              ))}
            </div>
          </div>
        ) : nonZeroTypes.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border bg-muted/20 px-4 py-6 text-center text-xs text-muted-foreground">
            Sync District booking confirmations or upload event PDFs to break
            down spending across movies, concerts, and dining.
          </div>
        ) : (
          <div className="space-y-3.5">
            <div
              className="flex h-4 w-full overflow-hidden rounded-full bg-muted p-0.5 ring-1 ring-border/60"
              role="group"
              aria-label="Spend by event type"
            >
              {nonZeroTypes.map((bucket) => {
                const color = getEventTypeColor(bucket.event_type);
                const label = formatEventTypeLabel(bucket.event_type);
                const isSelected =
                  selectedEventType?.toLowerCase() ===
                  bucket.event_type.toLowerCase();
                const isDimmed =
                  Boolean(selectedEventType) && !isSelected;

                return (
                  <Tooltip key={bucket.event_type}>
                    <TooltipTrigger asChild>
                      <button
                        type="button"
                        onClick={() =>
                          onSelectEventType?.(
                            isSelected ? null : bucket.event_type
                          )
                        }
                        aria-label={`${label}: ${formatINR(bucket.total_spend)} (${bucket.share_pct}%)`}
                        aria-pressed={isSelected}
                        style={{
                          width: `${Math.max(bucket.share_pct, 2)}%`,
                          backgroundColor: color,
                        }}
                        className={cn(
                          "h-full min-w-[6px] cursor-pointer transition-opacity first:rounded-l-full last:rounded-r-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                          isDimmed
                            ? "opacity-35 hover:opacity-75"
                            : "opacity-100 hover:brightness-110"
                        )}
                      />
                    </TooltipTrigger>
                    <TooltipContent side="top" className="space-y-0.5 text-xs">
                      <p className="font-semibold">
                        {label} · {Math.round(bucket.share_pct)}%
                      </p>
                      <p className="tabular-nums">
                        {formatINR(bucket.total_spend, { showDecimals: true })} ·{" "}
                        {bucket.booking_count}{" "}
                        {bucket.booking_count === 1 ? "booking" : "bookings"}
                      </p>
                      {bucket.convenience_fees > 0 && (
                        <p className="text-[11px] opacity-85 tabular-nums">
                          {formatINR(bucket.convenience_fees, {
                            showDecimals: true,
                          })}{" "}
                          convenience fees
                        </p>
                      )}
                    </TooltipContent>
                  </Tooltip>
                );
              })}
            </div>

            <div className="space-y-1.5">
              {nonZeroTypes.map((bucket) => {
                const color = getEventTypeColor(bucket.event_type);
                const label = formatEventTypeLabel(bucket.event_type);
                const isSelected =
                  selectedEventType?.toLowerCase() ===
                  bucket.event_type.toLowerCase();

                return (
                  <button
                    key={bucket.event_type}
                    type="button"
                    onClick={() =>
                      onSelectEventType?.(isSelected ? null : bucket.event_type)
                    }
                    aria-pressed={isSelected}
                    className={cn(
                      "flex w-full items-center justify-between gap-3 rounded-lg border px-3 py-2 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      isSelected
                        ? "border-primary/60 bg-accent/35 ring-1 ring-primary/30"
                        : "border-transparent bg-muted/25 hover:border-border hover:bg-muted/50"
                    )}
                  >
                    <div className="flex min-w-0 flex-1 items-center gap-2.5">
                      <span
                        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-white"
                        style={{ backgroundColor: color }}
                      >
                        {renderEventTypeIcon(bucket.event_type)}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-medium text-foreground">
                            {label}
                          </span>
                          <span className="text-xs font-medium tabular-nums text-muted-foreground">
                            {bucket.share_pct >= 1
                              ? `${Math.round(bucket.share_pct)}%`
                              : `${bucket.share_pct.toFixed(1)}%`}
                          </span>
                        </div>
                        <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                          {bucket.booking_count}{" "}
                          {bucket.booking_count === 1 ? "booking" : "bookings"}
                          {bucket.ticket_count > 0
                            ? ` · ${bucket.ticket_count} ${
                                bucket.ticket_count === 1 ? "ticket" : "tickets"
                              }`
                            : ""}
                          {bucket.convenience_fees > 0
                            ? ` · ${formatINR(bucket.convenience_fees)} conv. fees`
                            : ""}
                        </p>
                      </div>
                    </div>

                    <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                      {formatINR(bucket.total_spend)}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <Separator />

        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-foreground">
              Where your money went
            </h3>
            {fnbSpend > 0 && (
              <Badge
                variant="outline"
                className="text-[11px] font-normal tabular-nums"
              >
                Incl. {formatINR(fnbSpend)} F&amp;B ({fnbBookings}{" "}
                {fnbBookings === 1 ? "booking" : "bookings"})
              </Badge>
            )}
          </div>

          <CostSplitStack
            items={costSplit}
            baseLabel="Tickets & passes"
            baseColor={baseColor}
            totalDiscounts={totalDiscounts}
            totalHiddenFees={totalHiddenFees}
            netFeeImpact={netFeeImpact}
            isLoading={isLoading}
            emptyMessage="No event cost split recorded in this period yet."
          />
        </div>
      </CardContent>
    </Card>
  );
}
