"use client";

import { useState } from "react";
import {
  Car,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Flame,
  PieChart,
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
import { cn, formatINR } from "@/lib/utils";
import type { CostSplitItem, RidesVerticalMetrics } from "@/types";

interface RidesBreakdownCardProps {
  costSplit?: CostSplitItem[];
  ridesInsights?: RidesVerticalMetrics | null;
  totalRides?: number;
  totalDiscounts?: number;
  totalHiddenFees?: number;
  netFeeImpact?: number;
  selectedVehicle?: string | null;
  onSelectVehicle?: (vehicleType: string | null) => void;
  baseColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function RidesBreakdownCard({
  costSplit = [],
  ridesInsights,
  totalRides = 0,
  totalDiscounts = 0,
  totalHiddenFees = 0,
  netFeeImpact = 0,
  selectedVehicle = null,
  onSelectVehicle,
  baseColor = "#B45309",
  isLoading = false,
  className,
}: RidesBreakdownCardProps) {
  const [showAllVehicles, setShowAllVehicles] = useState(false);

  const vehicles = ridesInsights?.vehicle_breakdown ?? [];
  const topVehicleSpend = vehicles[0]?.total_spend ?? 0;
  const visibleVehicles = showAllVehicles ? vehicles : vehicles.slice(0, 5);
  const surgeCount = ridesInsights?.surge_rides_count ?? 0;
  const surgePct = ridesInsights?.surge_rides_pct ?? 0;
  const totalSurge = ridesInsights?.total_surge_fee ?? 0;

  return (
    <Card id="rides-cost-split" className={className}>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base font-semibold">
          <PieChart className="h-4 w-4 text-muted-foreground" />
          <span>Where your money went</span>
        </CardTitle>
        <CardDescription>
          Gross split across base fare, surge, booking fees, tolls/insurance,
          taxes, and tips
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-5">
        <CostSplitStack
          items={costSplit}
          baseLabel="Base fare"
          baseColor={baseColor}
          totalDiscounts={totalDiscounts}
          totalHiddenFees={totalHiddenFees}
          netFeeImpact={netFeeImpact}
          isLoading={isLoading}
          emptyMessage="No ride spending recorded in this period yet."
        />

        {!isLoading && totalRides > 0 && (
          <div
            className={cn(
              "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs",
              surgeCount > 0
                ? "border-amber-200 bg-amber-50/70 text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300"
                : "border-emerald-200 bg-emerald-50/70 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300"
            )}
          >
            <span className="inline-flex items-center gap-1.5">
              {surgeCount > 0 ? (
                <>
                  <Flame className="h-3.5 w-3.5 shrink-0" />
                  <span>
                    Surge hit{" "}
                    <strong>
                      {surgeCount}/{totalRides}
                    </strong>{" "}
                    rides ({Math.round(surgePct)}%)
                  </span>
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  <span>No surge fees detected across {totalRides} rides</span>
                </>
              )}
            </span>
            {surgeCount > 0 && (
              <strong className="tabular-nums">
                +{formatINR(totalSurge, { showDecimals: true })} surge extra
              </strong>
            )}
          </div>
        )}

        <Separator />

        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Car className="h-4 w-4 text-muted-foreground" />
              <h3 className="text-sm font-semibold text-foreground">
                Ride types &amp; vehicles
              </h3>
              {vehicles.length > 0 && (
                <Badge
                  variant="secondary"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {vehicles.length}
                </Badge>
              )}
            </div>

            {selectedVehicle && onSelectVehicle && (
              <Button
                type="button"
                variant="secondary"
                size="xs"
                onClick={() => onSelectVehicle(null)}
                className="gap-1"
              >
                <span className="max-w-[140px] truncate">{selectedVehicle}</span>
                <X className="h-3 w-3" />
              </Button>
            )}
          </div>

          {isLoading ? (
            <div className="space-y-2.5">
              {Array.from({ length: 3 }).map((_, idx) => (
                <Skeleton key={idx} className="h-12 w-full rounded-lg" />
              ))}
            </div>
          ) : vehicles.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border bg-muted/20 px-3 py-4 text-center text-xs text-muted-foreground">
              Sync Uber receipts or upload a ride PDF to compare Uber Premier,
              Uber Auto, Auto Saver, and Uber Go spend.
            </p>
          ) : (
            <div className="space-y-1.5">
              {visibleVehicles.map((vehicle, idx) => {
                const isSelected =
                  selectedVehicle?.toLowerCase() ===
                  vehicle.vehicle_type.toLowerCase();
                const barWidthPct =
                  topVehicleSpend > 0
                    ? Math.max(
                        4,
                        Math.round((vehicle.total_spend / topVehicleSpend) * 100)
                      )
                    : 0;

                return (
                  <button
                    key={vehicle.vehicle_type}
                    type="button"
                    onClick={() =>
                      onSelectVehicle?.(
                        isSelected ? null : vehicle.vehicle_type
                      )
                    }
                    aria-pressed={isSelected}
                    className={cn(
                      "group w-full rounded-lg border px-3 py-2 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      isSelected
                        ? "border-primary/60 bg-accent/35 ring-1 ring-primary/30"
                        : "border-transparent bg-muted/25 hover:border-border hover:bg-muted/50"
                    )}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex min-w-0 flex-1 items-center gap-2.5">
                        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-card text-[11px] font-semibold text-muted-foreground ring-1 ring-border">
                          {idx + 1}
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-sm font-medium text-foreground">
                            {vehicle.vehicle_type}
                          </p>
                          <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                            {vehicle.ride_count}{" "}
                            {vehicle.ride_count === 1 ? "ride" : "rides"} ·{" "}
                            {formatINR(vehicle.avg_fare)} avg
                            {vehicle.total_distance_km > 0
                              ? ` · ${vehicle.total_distance_km.toFixed(1)} km`
                              : ""}
                          </p>
                        </div>
                      </div>

                      <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                        {formatINR(vehicle.total_spend)}
                      </span>
                    </div>

                    <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${barWidthPct}%`,
                          backgroundColor: baseColor,
                          opacity: isSelected ? 1 : 0.75,
                        }}
                      />
                    </div>
                  </button>
                );
              })}

              {vehicles.length > 5 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  onClick={() => setShowAllVehicles((prev) => !prev)}
                  className="w-full gap-1 text-muted-foreground hover:text-foreground"
                >
                  {showAllVehicles ? (
                    <>
                      <span>Show top 5</span>
                      <ChevronUp className="h-3.5 w-3.5" />
                    </>
                  ) : (
                    <>
                      <span>Show all {vehicles.length} ride types</span>
                      <ChevronDown className="h-3.5 w-3.5" />
                    </>
                  )}
                </Button>
              )}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
