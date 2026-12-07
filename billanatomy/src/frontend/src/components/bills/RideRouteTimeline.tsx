"use client";

import {
  Car,
  Clock,
  ExternalLink,
  MapPin,
  Navigation,
  Star,
  User,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  cn,
  formatDurationMinutes,
  getGoogleMapsLocationUrl,
  getGoogleMapsRouteUrl,
  type RideMetadataInfo,
} from "@/lib/utils";

interface RideRouteTimelineProps {
  ride: RideMetadataInfo;
  compact?: boolean;
  showHeaderBadges?: boolean;
  showDriverRow?: boolean;
  className?: string;
}

export function RideRouteTimeline({
  ride,
  compact = false,
  showHeaderBadges = true,
  showDriverRow = true,
  className,
}: RideRouteTimelineProps) {
  const pickupMapUrl = getGoogleMapsLocationUrl(
    ride.pickup,
    ride.pickupLat,
    ride.pickupLng
  );
  const dropMapUrl = getGoogleMapsLocationUrl(
    ride.drop,
    ride.dropLat,
    ride.dropLng
  );
  const routeMapUrl = getGoogleMapsRouteUrl({
    pickup: ride.pickup,
    drop: ride.drop,
    pickupLat: ride.pickupLat,
    pickupLng: ride.pickupLng,
    dropLat: ride.dropLat,
    dropLng: ride.dropLng,
  });

  const hasRouteStops = Boolean(ride.pickup || ride.drop);
  const durationLabel = formatDurationMinutes(ride.durationMinutes);
  const hasHeaderContent =
    showHeaderBadges &&
    Boolean(
      ride.vehicleType ||
        ride.licensePlate ||
        ride.distanceKm ||
        durationLabel
    );
  const hasFooterContent =
    showDriverRow && Boolean(ride.driverName || ride.driverRating || routeMapUrl);

  if (!hasHeaderContent && !hasRouteStops && !hasFooterContent) {
    return null;
  }

  return (
    <div
      className={cn(
        "space-y-3 rounded-xl border border-border bg-card",
        compact ? "p-3" : "p-3.5",
        className
      )}
    >
      {hasHeaderContent && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {ride.vehicleType && (
              <Badge variant="secondary" className="gap-1 text-[11px] font-medium">
                <Car className="h-3 w-3" />
                <span>{ride.vehicleType}</span>
              </Badge>
            )}
            {ride.licensePlate && (
              <Badge
                variant="outline"
                className="font-mono text-[11px] font-semibold tracking-wider uppercase"
              >
                {ride.licensePlate}
              </Badge>
            )}
          </div>

          {(ride.distanceKm || durationLabel) && (
            <div className="flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
              {ride.distanceKm !== null && (
                <span>{ride.distanceKm.toFixed(2)} km</span>
              )}
              {ride.distanceKm !== null && durationLabel && (
                <span aria-hidden="true">·</span>
              )}
              {durationLabel && (
                <span className="inline-flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  <span>{durationLabel}</span>
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {hasRouteStops && (
        <div className="relative space-y-3 pl-5">
          {ride.pickup && ride.drop && (
            <span
              className="absolute top-2.5 bottom-2.5 left-[7px] w-px bg-border"
              aria-hidden="true"
            />
          )}

          {ride.pickup && (
            <div className="relative flex items-start justify-between gap-2">
              <span
                className="absolute top-1.5 -left-5 h-2.5 w-2.5 rounded-full border-2 border-emerald-600 bg-card dark:border-emerald-400"
                aria-hidden="true"
              />
              <div className="min-w-0 flex-1 space-y-0.5">
                <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
                  <span>Pickup</span>
                  {ride.pickupTime && (
                    <>
                      <span aria-hidden="true">·</span>
                      <span className="font-semibold text-foreground tabular-nums">
                        {ride.pickupTime}
                      </span>
                    </>
                  )}
                </div>
                <p
                  className={cn(
                    "text-xs leading-snug text-foreground",
                    compact && "line-clamp-2"
                  )}
                  title={ride.pickup}
                >
                  {ride.pickup}
                </p>
              </div>

              {pickupMapUrl && (
                <a
                  href={pickupMapUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Open pickup location in Google Maps"
                  className="inline-flex shrink-0 items-center gap-1 rounded-md border border-border bg-muted/40 px-1.5 py-0.5 text-[11px] font-medium text-primary transition-colors hover:bg-muted"
                >
                  <MapPin className="h-3 w-3" />
                  <span>Map</span>
                  <ExternalLink className="h-2.5 w-2.5" />
                </a>
              )}
            </div>
          )}

          {ride.drop && (
            <div className="relative flex items-start justify-between gap-2">
              <span
                className="absolute top-1.5 -left-5 h-2.5 w-2.5 rounded-[2px] bg-foreground"
                aria-hidden="true"
              />
              <div className="min-w-0 flex-1 space-y-0.5">
                <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
                  <span>Drop</span>
                  {ride.dropTime && (
                    <>
                      <span aria-hidden="true">·</span>
                      <span className="font-semibold text-foreground tabular-nums">
                        {ride.dropTime}
                      </span>
                    </>
                  )}
                </div>
                <p
                  className={cn(
                    "text-xs leading-snug text-foreground",
                    compact && "line-clamp-2"
                  )}
                  title={ride.drop}
                >
                  {ride.drop}
                </p>
              </div>

              {dropMapUrl && (
                <a
                  href={dropMapUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Open drop location in Google Maps"
                  className="inline-flex shrink-0 items-center gap-1 rounded-md border border-border bg-muted/40 px-1.5 py-0.5 text-[11px] font-medium text-primary transition-colors hover:bg-muted"
                >
                  <MapPin className="h-3 w-3" />
                  <span>Map</span>
                  <ExternalLink className="h-2.5 w-2.5" />
                </a>
              )}
            </div>
          )}
        </div>
      )}

      {hasFooterContent && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2.5 text-xs">
          {ride.driverName ? (
            <div className="flex items-center gap-1.5 text-muted-foreground">
              <User className="h-3.5 w-3.5 shrink-0" />
              <span>
                Driver:{" "}
                <strong className="font-medium text-foreground">
                  {ride.driverName}
                </strong>
              </span>
              {ride.driverRating !== null && (
                <Badge
                  variant="outline"
                  className="h-4 gap-0.5 px-1.5 py-0 text-[10px] font-semibold tabular-nums"
                >
                  <Star className="h-2.5 w-2.5 fill-amber-400 text-amber-500" />
                  <span>{ride.driverRating.toFixed(2)}</span>
                </Badge>
              )}
            </div>
          ) : (
            <span />
          )}

          {routeMapUrl && (
            <Button
              asChild
              variant="outline"
              size="xs"
              className="gap-1 text-primary"
            >
              <a
                href={routeMapUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                <Navigation className="h-3 w-3" />
                <span>Route on Google Maps</span>
                <ExternalLink className="h-2.5 w-2.5" />
              </a>
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
