"use client";

import Link from "next/link";
import { ArrowUpRight, Layers, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { VERTICAL_META, isRouteReady } from "@/lib/constants";
import { cn, formatINR } from "@/lib/utils";
import type { Vertical, VerticalSpendBucket } from "@/types";

interface SpendByVerticalBarProps {
  buckets?: VerticalSpendBucket[];
  totalSpend?: number;
  selectedVertical?: string | null;
  onSelectVertical?: (vertical: string | null) => void;
  isLoading?: boolean;
  className?: string;
}

export function SpendByVerticalBar({
  buckets = [],
  totalSpend = 0,
  selectedVertical = null,
  onSelectVertical,
  isLoading = false,
  className,
}: SpendByVerticalBarProps) {
  const nonZeroBuckets = buckets.filter((b) => b.total_spend > 0);
  const selectedMeta = selectedVertical
    ? VERTICAL_META[selectedVertical as Vertical]
    : undefined;
  const selectedRouteReady = selectedMeta ? isRouteReady(selectedMeta.href) : false;

  return (
    <Card id="spend-by-vertical" className={className}>
      <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            <Layers className="h-4 w-4 text-muted-foreground" />
            <span>Spend by vertical</span>
          </CardTitle>
          <CardDescription>
            {nonZeroBuckets.length > 0
              ? `Breakdown across ${nonZeroBuckets.length} active ${
                  nonZeroBuckets.length === 1 ? "category" : "categories"
                } — click any vertical to filter orders`
              : "Cross-app spending distribution across food, rides, groceries, and events"}
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selectedVertical && (
            <>
              {selectedMeta && selectedRouteReady && (
                <Button asChild variant="outline" size="xs" className="gap-1">
                  <Link href={selectedMeta.href}>
                    <span>Open {selectedMeta.label}</span>
                    <ArrowUpRight className="h-3 w-3" />
                  </Link>
                </Button>
              )}
              {onSelectVertical && (
                <Button
                  type="button"
                  variant="secondary"
                  size="xs"
                  onClick={() => onSelectVertical(null)}
                  className="gap-1"
                >
                  <span>Filtered: {selectedMeta?.label ?? selectedVertical}</span>
                  <X className="h-3 w-3" />
                </Button>
              )}
            </>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-4 w-full rounded-full" />
            <div className="flex flex-wrap gap-3">
              {Array.from({ length: 4 }).map((_, idx) => (
                <Skeleton key={idx} className="h-4 w-28" />
              ))}
            </div>
          </div>
        ) : nonZeroBuckets.length === 0 || totalSpend <= 0 ? (
          <div className="space-y-2.5">
            <div className="h-3.5 w-full rounded-full bg-muted" />
            <p className="text-xs text-muted-foreground">
              No spending recorded in this period yet.
            </p>
          </div>
        ) : (
          <>
            <div
              className="flex h-4 w-full overflow-hidden rounded-full bg-muted p-0.5 ring-1 ring-border/60"
              role="group"
              aria-label="Spend distribution by vertical"
            >
              {nonZeroBuckets.map((bucket) => {
                const meta = VERTICAL_META[bucket.vertical as Vertical];
                const color = meta?.color ?? "#A3A3A3";
                const label = meta?.label ?? bucket.vertical;
                const isSelected = selectedVertical === bucket.vertical;
                const isDimmed =
                  Boolean(selectedVertical) &&
                  selectedVertical !== bucket.vertical;

                return (
                  <Tooltip key={bucket.vertical}>
                    <TooltipTrigger asChild>
                      <button
                        type="button"
                        onClick={() =>
                          onSelectVertical?.(
                            isSelected ? null : bucket.vertical
                          )
                        }
                        aria-label={`${label}: ${formatINR(bucket.total_spend)} (${bucket.share_pct}%)`}
                        aria-pressed={isSelected}
                        style={{
                          width: `${Math.max(bucket.share_pct, 1.5)}%`,
                          backgroundColor: color,
                        }}
                        className={cn(
                          "h-full min-w-[6px] cursor-pointer transition-opacity first:rounded-l-full last:rounded-r-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                          isDimmed ? "opacity-35 hover:opacity-75" : "opacity-100 hover:brightness-110"
                        )}
                      />
                    </TooltipTrigger>
                    <TooltipContent side="top" className="space-y-0.5 text-xs">
                      <p className="font-semibold">
                        {label} · {Math.round(bucket.share_pct)}%
                      </p>
                      <p className="tabular-nums">
                        {formatINR(bucket.total_spend, { showDecimals: true })} ·{" "}
                        {bucket.bill_count}{" "}
                        {bucket.bill_count === 1 ? "order" : "orders"}
                      </p>
                      {bucket.total_fees > 0 && (
                        <p className="text-[11px] opacity-85 tabular-nums">
                          {formatINR(bucket.total_fees, { showDecimals: true })}{" "}
                          in extra fees
                        </p>
                      )}
                    </TooltipContent>
                  </Tooltip>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
              {nonZeroBuckets.map((bucket) => {
                const meta = VERTICAL_META[bucket.vertical as Vertical];
                const color = meta?.color ?? "#A3A3A3";
                const label = meta?.label ?? bucket.vertical;
                const isSelected = selectedVertical === bucket.vertical;
                const isDimmed =
                  Boolean(selectedVertical) &&
                  selectedVertical !== bucket.vertical;
                const shareDisplay =
                  bucket.share_pct >= 1
                    ? `${Math.round(bucket.share_pct)}%`
                    : `${bucket.share_pct.toFixed(1)}%`;

                return (
                  <button
                    key={bucket.vertical}
                    type="button"
                    onClick={() =>
                      onSelectVertical?.(isSelected ? null : bucket.vertical)
                    }
                    aria-pressed={isSelected}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-md px-1.5 py-1 transition-all hover:bg-muted",
                      isSelected && "bg-muted font-semibold ring-1 ring-border",
                      isDimmed && "opacity-55"
                    )}
                  >
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-full"
                      style={{ backgroundColor: color }}
                      aria-hidden="true"
                    />
                    <span className="text-foreground">{label}</span>
                    <span className="font-medium tabular-nums text-muted-foreground">
                      {shareDisplay}
                    </span>
                    <span className="hidden text-[11px] tabular-nums text-muted-foreground sm:inline">
                      ({formatINR(bucket.total_spend)})
                    </span>
                  </button>
                );
              })}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
