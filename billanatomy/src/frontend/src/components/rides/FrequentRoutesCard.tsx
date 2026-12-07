"use client";

import { useState } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Flame,
  MapPin,
  Navigation,
  Route,
  X,
} from "lucide-react";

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
import { cn, formatINR, getGoogleMapsRouteUrl } from "@/lib/utils";
import type { FrequentRouteStat } from "@/types";

export interface SelectedRouteFilter {
  pickup: string;
  drop: string;
}

interface FrequentRoutesCardProps {
  routes?: FrequentRouteStat[];
  selectedRoute?: SelectedRouteFilter | null;
  onSelectRoute?: (route: SelectedRouteFilter | null) => void;
  accentColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function FrequentRoutesCard({
  routes = [],
  selectedRoute = null,
  onSelectRoute,
  accentColor = "#B45309",
  isLoading = false,
  className,
}: FrequentRoutesCardProps) {
  const [showAllRoutes, setShowAllRoutes] = useState(false);

  const visibleRoutes = showAllRoutes ? routes : routes.slice(0, 5);
  const topCount = routes[0]?.ride_count ?? 0;

  return (
    <Card id="rides-routes" className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Route className="h-4 w-4 text-muted-foreground" />
              <span>Frequent routes</span>
              {routes.length > 0 && (
                <Badge
                  variant="secondary"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {routes.length}
                </Badge>
              )}
            </CardTitle>
            <CardDescription>
              Most repeated pickup-to-drop corridors — click any route to filter
              ride history
            </CardDescription>
          </div>

          {selectedRoute && onSelectRoute && (
            <Button
              type="button"
              variant="secondary"
              size="xs"
              onClick={() => onSelectRoute(null)}
              className="gap-1"
            >
              <span className="max-w-[160px] truncate">
                {selectedRoute.pickup} → {selectedRoute.drop}
              </span>
              <X className="h-3 w-3" />
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-2.5">
            {Array.from({ length: 4 }).map((_, idx) => (
              <Skeleton key={idx} className="h-14 w-full rounded-lg" />
            ))}
          </div>
        ) : routes.length === 0 ? (
          <div className="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <MapPin className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No pickup/drop routes captured yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Frequent corridors appear here once Uber trip emails or PDFs with
              pickup and drop locations are parsed.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {visibleRoutes.map((route, idx) => {
              const isSelected = Boolean(
                selectedRoute &&
                  selectedRoute.pickup.toLowerCase() ===
                    route.pickup.toLowerCase() &&
                  selectedRoute.drop.toLowerCase() === route.drop.toLowerCase()
              );
              const barPct =
                topCount > 0
                  ? Math.max(8, Math.round((route.ride_count / topCount) * 100))
                  : 0;
              const routeMapUrl = getGoogleMapsRouteUrl({
                pickup: route.pickup,
                drop: route.drop,
                pickupLat: route.pickup_lat,
                pickupLng: route.pickup_lng,
                dropLat: route.drop_lat,
                dropLng: route.drop_lng,
              });

              return (
                <div
                  key={`${route.pickup}::${route.drop}`}
                  className={cn(
                    "group flex items-stretch gap-2 rounded-lg border px-3 py-2.5 transition-all",
                    isSelected
                      ? "border-primary/60 bg-accent/35 ring-1 ring-primary/30"
                      : "border-border/60 bg-background hover:border-foreground/20 hover:bg-muted/40"
                  )}
                >
                  <button
                    type="button"
                    onClick={() =>
                      onSelectRoute?.(
                        isSelected
                          ? null
                          : { pickup: route.pickup, drop: route.drop }
                      )
                    }
                    aria-pressed={isSelected}
                    className="min-w-0 flex-1 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex min-w-0 flex-1 items-start gap-2.5">
                        <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-card text-[11px] font-semibold text-muted-foreground ring-1 ring-border">
                          {idx + 1}
                        </span>
                        <div className="min-w-0 flex-1 space-y-1">
                          <div
                            title={route.route_label}
                            className="flex flex-wrap items-center gap-1 text-sm font-medium text-foreground"
                          >
                            <span className="max-w-full truncate">
                              {route.pickup}
                            </span>
                            <ArrowRight className="h-3 w-3 shrink-0 text-muted-foreground" />
                            <span className="max-w-full truncate">
                              {route.drop}
                            </span>
                          </div>
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground tabular-nums">
                            <span>
                              {route.ride_count}{" "}
                              {route.ride_count === 1 ? "ride" : "rides"}
                            </span>
                            <span aria-hidden="true">·</span>
                            <span>{formatINR(route.avg_fare)} avg</span>
                            {route.avg_distance_km !== null &&
                              route.avg_distance_km !== undefined && (
                                <>
                                  <span aria-hidden="true">·</span>
                                  <span>
                                    {route.avg_distance_km.toFixed(1)} km avg
                                  </span>
                                </>
                              )}
                            {route.surge_total > 0 && (
                              <>
                                <span aria-hidden="true">·</span>
                                <span className="inline-flex items-center gap-0.5 text-amber-700 dark:text-amber-400">
                                  <Flame className="h-3 w-3" />
                                  <span>
                                    {formatINR(route.surge_total)} surge
                                  </span>
                                </span>
                              </>
                            )}
                          </div>
                        </div>
                      </div>

                      <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                        {formatINR(route.total_spend)}
                      </span>
                    </div>

                    <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${barPct}%`,
                          backgroundColor: accentColor,
                          opacity: isSelected ? 1 : 0.75,
                        }}
                      />
                    </div>
                  </button>

                  {routeMapUrl && (
                    <a
                      href={routeMapUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      title="Open route in Google Maps"
                      aria-label={`Open ${route.route_label} in Google Maps`}
                      className="inline-flex shrink-0 items-center gap-1 self-start rounded-md border border-border bg-muted/40 px-2 py-1 text-[11px] font-medium text-primary transition-colors hover:bg-muted"
                    >
                      <Navigation className="h-3 w-3" />
                      <ExternalLink className="h-2.5 w-2.5" />
                    </a>
                  )}
                </div>
              );
            })}

            {routes.length > 5 && (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={() => setShowAllRoutes((prev) => !prev)}
                className="w-full gap-1 text-muted-foreground hover:text-foreground"
              >
                {showAllRoutes ? (
                  <>
                    <span>Show top 5</span>
                    <ChevronUp className="h-3.5 w-3.5" />
                  </>
                ) : (
                  <>
                    <span>Show all {routes.length} routes</span>
                    <ChevronDown className="h-3.5 w-3.5" />
                  </>
                )}
              </Button>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
