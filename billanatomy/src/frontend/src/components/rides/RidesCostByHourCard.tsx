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
import { Clock, Flame } from "lucide-react";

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
import { formatINR } from "@/lib/utils";
import type { HourlyRideStat } from "@/types";

type HourlyMetricMode = "cost_per_km" | "avg_fare" | "ride_count";

interface HourlyChartDatum {
  hour: number;
  hourLabel: string;
  hourWindow: string;
  metricValue: number;
  rideCount: number;
  totalSpend: number;
  totalDistanceKm: number;
  avgCostPerKm: number | null;
  avgFare: number;
  surgeTotal: number;
  hasSurge: boolean;
}

function formatHourShort(hour: number): string {
  const normalized = ((hour % 24) + 24) % 24;
  if (normalized === 0) return "12 AM";
  if (normalized < 12) return `${normalized} AM`;
  if (normalized === 12) return "12 PM";
  return `${normalized - 12} PM`;
}

function formatHourWindow(hour: number): string {
  const start = formatHourShort(hour);
  const end = formatHourShort((hour + 1) % 24);
  return `${start} – ${end}`;
}

function HourlyRideTooltip({ active, payload }: TooltipContentProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const datum = payload[0]?.payload as HourlyChartDatum | undefined;
  if (!datum) {
    return null;
  }

  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="font-semibold text-foreground">{datum.hourWindow}</p>
      <div className="mt-1.5 space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Avg cost/km</span>
          <span className="font-semibold text-foreground">
            {datum.avgCostPerKm !== null
              ? `${formatINR(datum.avgCostPerKm, { showDecimals: true })}/km`
              : "No km data"}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Avg fare</span>
          <span className="font-medium text-foreground">
            {formatINR(datum.avgFare, { showDecimals: true })}
          </span>
        </div>
        {datum.totalDistanceKm > 0 && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-muted-foreground">Distance</span>
            <span>{datum.totalDistanceKm.toFixed(1)} km</span>
          </div>
        )}
        {datum.surgeTotal > 0 && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-muted-foreground">Surge extra</span>
            <span className="font-medium text-amber-700 dark:text-amber-400">
              {formatINR(datum.surgeTotal, { showDecimals: true })}
            </span>
          </div>
        )}
        <div className="flex items-center justify-between gap-4 border-t border-border/60 pt-1 text-[11px] text-muted-foreground">
          <span>
            {datum.rideCount} {datum.rideCount === 1 ? "ride" : "rides"}
          </span>
          <span>{formatINR(datum.totalSpend)} total</span>
        </div>
      </div>
    </div>
  );
}

interface RidesCostByHourCardProps {
  hourlyStats?: HourlyRideStat[];
  barColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function RidesCostByHourCard({
  hourlyStats = [],
  barColor = "#B45309",
  isLoading = false,
  className,
}: RidesCostByHourCardProps) {
  const [selectedMetric, setSelectedMetric] =
    useState<HourlyMetricMode>("cost_per_km");

  const distanceHours = hourlyStats.filter(
    (h) => h.avg_cost_per_km !== null && h.avg_cost_per_km !== undefined
  );
  const hasDistanceData = distanceHours.length > 0;
  const effectiveMetric: HourlyMetricMode =
    selectedMetric === "cost_per_km" && !hasDistanceData && hourlyStats.length > 0
      ? "avg_fare"
      : selectedMetric;

  const sourceBuckets =
    effectiveMetric === "cost_per_km" ? distanceHours : hourlyStats;

  const chartData: HourlyChartDatum[] = sourceBuckets.map((bucket) => {
    const metricValue =
      effectiveMetric === "cost_per_km"
        ? (bucket.avg_cost_per_km ?? 0)
        : effectiveMetric === "avg_fare"
          ? bucket.avg_fare
          : bucket.ride_count;

    return {
      hour: bucket.hour,
      hourLabel: formatHourShort(bucket.hour),
      hourWindow: formatHourWindow(bucket.hour),
      metricValue,
      rideCount: bucket.ride_count,
      totalSpend: bucket.total_spend,
      totalDistanceKm: bucket.total_distance_km,
      avgCostPerKm: bucket.avg_cost_per_km ?? null,
      avgFare: bucket.avg_fare,
      surgeTotal: bucket.surge_total,
      hasSurge: bucket.surge_total > 0,
    };
  });

  const peakCostHour =
    distanceHours.length > 0
      ? distanceHours.reduce((best, cur) =>
          (cur.avg_cost_per_km ?? 0) > (best.avg_cost_per_km ?? 0) ? cur : best
        )
      : null;
  const peakCostPerKm = peakCostHour?.avg_cost_per_km ?? null;
  const cheapestCostHour =
    distanceHours.length >= 2
      ? distanceHours.reduce((best, cur) =>
          (cur.avg_cost_per_km ?? Infinity) < (best.avg_cost_per_km ?? Infinity)
            ? cur
            : best
        )
      : null;
  const cheapestCostPerKm = cheapestCostHour?.avg_cost_per_km ?? null;
  const surgeHoursCount = hourlyStats.filter((h) => h.surge_total > 0).length;
  const omittedDistanceHours = hourlyStats.length - distanceHours.length;
  const chartHeightPx = Math.max(210, Math.min(440, chartData.length * 36 + 24));

  return (
    <Card id="rides-hourly" className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Clock className="h-4 w-4 text-muted-foreground" />
              <span>Cost per km by hour</span>
            </CardTitle>
            <CardDescription>
              Time-of-day ride efficiency — surge hours highlighted in dark orange
            </CardDescription>
          </div>

          <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5">
            <Button
              type="button"
              size="xs"
              variant={effectiveMetric === "cost_per_km" ? "secondary" : "ghost"}
              disabled={!hasDistanceData}
              onClick={() => setSelectedMetric("cost_per_km")}
            >
              ₹/km
            </Button>
            <Button
              type="button"
              size="xs"
              variant={effectiveMetric === "avg_fare" ? "secondary" : "ghost"}
              onClick={() => setSelectedMetric("avg_fare")}
            >
              Avg fare
            </Button>
            <Button
              type="button"
              size="xs"
              variant={effectiveMetric === "ride_count" ? "secondary" : "ghost"}
              onClick={() => setSelectedMetric("ride_count")}
            >
              Rides
            </Button>
          </div>
        </div>

        {!isLoading && hourlyStats.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            {peakCostHour && peakCostPerKm !== null && (
              <Badge
                variant="outline"
                className="text-[11px] font-normal tabular-nums"
              >
                Peak: {formatHourShort(peakCostHour.hour)} (
                {formatINR(peakCostPerKm)}/km)
              </Badge>
            )}
            {cheapestCostHour &&
              cheapestCostPerKm !== null &&
              cheapestCostHour.hour !== peakCostHour?.hour && (
                <Badge
                  variant="outline"
                  className="text-[11px] font-normal tabular-nums"
                >
                  Lowest: {formatHourShort(cheapestCostHour.hour)} (
                  {formatINR(cheapestCostPerKm)}/km)
                </Badge>
              )}
            {surgeHoursCount > 0 && (
              <Badge
                variant="outline"
                className="gap-1 border-amber-200 bg-amber-50 text-[11px] font-normal text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
              >
                <Flame className="h-3 w-3" />
                <span>
                  {surgeHoursCount} surge{" "}
                  {surgeHoursCount === 1 ? "hour" : "hours"}
                </span>
              </Badge>
            )}
          </div>
        )}
      </CardHeader>

      <CardContent className="space-y-3">
        {isLoading ? (
          <Skeleton className="h-56 w-full rounded-lg" />
        ) : hourlyStats.length === 0 ? (
          <div className="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <Clock className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No hourly ride data yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Sync Uber receipts or upload a ride PDF to map cost per km across
              hours of the day.
            </p>
          </div>
        ) : (
          <>
            {selectedMetric === "cost_per_km" && !hasDistanceData && (
              <div className="rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                No distance (km) data was captured in these rides — displaying
                average fare by hour instead.
              </div>
            )}

            <div style={{ height: chartHeightPx }} className="w-full">
              <ResponsiveContainer
                width="100%"
                height="100%"
                initialDimension={{ width: 480, height: 220 }}
              >
                <BarChart
                  data={chartData}
                  layout="vertical"
                  margin={{ top: 4, right: 16, left: 4, bottom: 0 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    horizontal={false}
                    stroke="var(--border)"
                  />
                  <XAxis
                    type="number"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                    tickFormatter={(val: number) =>
                      effectiveMetric === "cost_per_km"
                        ? `₹${Math.round(val)}/km`
                        : effectiveMetric === "avg_fare"
                          ? `₹${Math.round(val)}`
                          : `${Math.round(val)}`
                    }
                  />
                  <YAxis
                    type="category"
                    dataKey="hourLabel"
                    width={52}
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                  />
                  <Tooltip
                    cursor={{ fill: "var(--muted)", opacity: 0.45 }}
                    content={HourlyRideTooltip}
                  />
                  <Bar
                    dataKey="metricValue"
                    radius={[0, 4, 4, 0]}
                    maxBarSize={22}
                  >
                    {chartData.map((entry) => (
                      <Cell
                        key={`hour-${entry.hour}`}
                        fill={entry.hasSurge ? "#C2410C" : barColor}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
              <div className="flex items-center gap-3">
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="h-2.5 w-2.5 rounded-xs"
                    style={{ backgroundColor: barColor }}
                  />
                  <span>Standard hour</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-xs bg-[#C2410C]" />
                  <span>With surge fee</span>
                </span>
              </div>

              {effectiveMetric === "cost_per_km" && omittedDistanceHours > 0 && (
                <span>
                  {omittedDistanceHours} distance-less{" "}
                  {omittedDistanceHours === 1 ? "hour" : "hours"} omitted (switch
                  to Avg fare to see all)
                </span>
              )}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
