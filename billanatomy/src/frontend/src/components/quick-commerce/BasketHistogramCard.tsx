"use client";

import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn, formatINR } from "@/lib/utils";
import type { BasketHistogramBucket } from "@/types";

type HistogramMetricMode = "order_count" | "total_spend";

interface HistogramChartDatum {
  label: string;
  minAmount: number;
  maxAmount: number | null;
  orderCount: number;
  totalSpend: number;
  metricValue: number;
  isSmallCartZone: boolean;
}

function BasketHistogramTooltip({ active, payload }: TooltipContentProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const datum = payload[0]?.payload as HistogramChartDatum | undefined;
  if (!datum) {
    return null;
  }

  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="font-semibold text-foreground">{datum.label}</p>
      <div className="mt-1.5 space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Orders</span>
          <span className="font-semibold text-foreground">
            {datum.orderCount}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Total spend</span>
          <span className="font-medium text-foreground">
            {formatINR(datum.totalSpend, { showDecimals: true })}
          </span>
        </div>
        {datum.orderCount > 0 && (
          <div className="flex items-center justify-between gap-4 border-t border-border/60 pt-1 text-[11px] text-muted-foreground">
            <span>Avg basket</span>
            <span>
              {formatINR(datum.totalSpend / datum.orderCount, {
                showDecimals: true,
              })}
            </span>
          </div>
        )}
        {datum.isSmallCartZone && (
          <p className="text-[11px] text-amber-700 dark:text-amber-400">
            Typical small-cart fee threshold zone
          </p>
        )}
      </div>
    </div>
  );
}

interface BasketHistogramCardProps {
  buckets?: BasketHistogramBucket[];
  avgBasketSize?: number;
  smallCartCount?: number;
  selectedBucketLabel?: string | null;
  onSelectBucket?: (bucket: BasketHistogramBucket | null) => void;
  barColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function BasketHistogramCard({
  buckets = [],
  avgBasketSize = 0,
  smallCartCount = 0,
  selectedBucketLabel = null,
  onSelectBucket,
  barColor = "#2563EB",
  isLoading = false,
  className,
}: BasketHistogramCardProps) {
  const [metricMode, setMetricMode] =
    useState<HistogramMetricMode>("order_count");

  const hasAnyOrders = buckets.some((b) => b.order_count > 0);
  const chartData: HistogramChartDatum[] = buckets.map((bucket) => ({
    label: bucket.label,
    minAmount: bucket.min_amount,
    maxAmount: bucket.max_amount ?? null,
    orderCount: bucket.order_count,
    totalSpend: bucket.total_spend,
    metricValue:
      metricMode === "order_count" ? bucket.order_count : bucket.total_spend,
    isSmallCartZone: bucket.min_amount === 0,
  }));

  const peakBucket = hasAnyOrders
    ? buckets.reduce((best, cur) =>
        cur.order_count > best.order_count ? cur : best
      )
    : null;

  const handleToggleBucket = (label: string) => {
    if (!onSelectBucket) {
      return;
    }
    if (selectedBucketLabel === label) {
      onSelectBucket(null);
      return;
    }
    const found = buckets.find((b) => b.label === label) ?? null;
    onSelectBucket(found);
  };

  return (
    <Card id="qc-histogram" className={cn("flex flex-col justify-between", className)}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <BarChart3 className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">Basket size distribution</span>
            </CardTitle>
            <CardDescription>
              Order value brackets — click to filter
            </CardDescription>
          </div>

          <div className="flex shrink-0 items-center gap-1.5">
            {selectedBucketLabel && onSelectBucket && (
              <Button
                type="button"
                variant="secondary"
                size="xs"
                onClick={() => onSelectBucket(null)}
                className="gap-1"
              >
                <span>{selectedBucketLabel}</span>
                <X className="h-3 w-3" />
              </Button>
            )}
            <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5">
              <Button
                type="button"
                size="xs"
                variant={metricMode === "order_count" ? "secondary" : "ghost"}
                onClick={() => setMetricMode("order_count")}
              >
                Orders
              </Button>
              <Button
                type="button"
                size="xs"
                variant={metricMode === "total_spend" ? "secondary" : "ghost"}
                onClick={() => setMetricMode("total_spend")}
              >
                Spend ₹
              </Button>
            </div>
          </div>
        </div>

        {!isLoading && hasAnyOrders && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            {peakBucket && peakBucket.order_count > 0 && (
              <Badge
                variant="outline"
                className="text-[11px] font-normal tabular-nums"
              >
                Most common: {peakBucket.label} ({peakBucket.order_count})
              </Badge>
            )}
            <Badge
              variant="outline"
              className="text-[11px] font-normal tabular-nums"
            >
              Avg basket: {formatINR(avgBasketSize)}
            </Badge>
            {smallCartCount > 0 && (
              <Badge
                variant="outline"
                className="border-amber-200 bg-amber-50 text-[11px] font-normal text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
              >
                Sub-₹200 small-cart zone highlighted
              </Badge>
            )}
          </div>
        )}
      </CardHeader>

      <CardContent className="flex-1 space-y-4">
        {isLoading ? (
          <Skeleton className="h-56 w-full rounded-lg" />
        ) : !hasAnyOrders ? (
          <div className="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <BarChart3 className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No basket data yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Sync Blinkit order emails or upload Blinkit PDF invoices to map
              your basket size distribution.
            </p>
          </div>
        ) : (
          <>
            <div className="h-52 w-full">
              <ResponsiveContainer
                width="100%"
                height="100%"
                initialDimension={{ width: 460, height: 208 }}
              >
                <BarChart
                  data={chartData}
                  margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    vertical={false}
                    stroke="var(--border)"
                  />
                  <XAxis
                    dataKey="label"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                  />
                  <YAxis
                    allowDecimals={false}
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                    tickFormatter={(val: number) =>
                      metricMode === "total_spend"
                        ? val >= 1000
                          ? `₹${Math.round(val / 1000)}k`
                          : `₹${val}`
                        : String(val)
                    }
                  />
                  <Tooltip
                    cursor={{ fill: "var(--muted)", opacity: 0.45 }}
                    content={BasketHistogramTooltip}
                  />
                  <Bar
                    dataKey="metricValue"
                    radius={[4, 4, 0, 0]}
                    maxBarSize={48}
                    className={onSelectBucket ? "cursor-pointer" : undefined}
                    onClick={(entry) => {
                      if (
                        entry?.payload &&
                        typeof (entry.payload as HistogramChartDatum).label ===
                          "string"
                      ) {
                        handleToggleBucket(
                          (entry.payload as HistogramChartDatum).label
                        );
                      }
                    }}
                  >
                    {chartData.map((entry) => {
                      const baseFill =
                        entry.isSmallCartZone && smallCartCount > 0
                          ? "#D97706"
                          : barColor;
                      const isDimmed =
                        Boolean(selectedBucketLabel) &&
                        selectedBucketLabel !== entry.label;
                      return (
                        <Cell
                          key={entry.label}
                          fill={baseFill}
                          fillOpacity={isDimmed ? 0.35 : 0.92}
                        />
                      );
                    })}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 border-t border-border/60 pt-3">
              {buckets.map((bucket) => {
                const isSelected = selectedBucketLabel === bucket.label;
                return (
                  <button
                    key={bucket.label}
                    type="button"
                    disabled={bucket.order_count === 0}
                    onClick={() => handleToggleBucket(bucket.label)}
                    aria-pressed={isSelected}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-colors tabular-nums",
                      isSelected
                        ? "border-primary/60 bg-accent text-accent-foreground"
                        : bucket.order_count > 0
                          ? "border-border bg-background text-foreground hover:bg-muted"
                          : "cursor-default border-border/50 bg-muted/20 text-muted-foreground/60"
                    )}
                  >
                    <span>{bucket.label}</span>
                    <span className="rounded bg-muted px-1 py-0.2 text-[10px] text-muted-foreground">
                      {bucket.order_count}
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
