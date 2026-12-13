"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp, MapPin, X } from "lucide-react";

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
import type { VenueStat } from "@/types";

interface TopVenuesCardProps {
  venues?: VenueStat[];
  selectedVenue?: string | null;
  onSelectVenue?: (venue: string | null) => void;
  accentColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function TopVenuesCard({
  venues = [],
  selectedVenue = null,
  onSelectVenue,
  accentColor = "#7C3AED",
  isLoading = false,
  className,
}: TopVenuesCardProps) {
  const [showAll, setShowAll] = useState(false);

  const visibleVenues = showAll ? venues : venues.slice(0, 5);
  const topSpend = venues[0]?.total_spend ?? 0;

  return (
    <Card className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <MapPin className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">Top venues &amp; cinemas</span>
              {venues.length > 0 && (
                <Badge
                  variant="secondary"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {venues.length}
                </Badge>
              )}
            </CardTitle>
            <CardDescription>
              Most visited theatres, arenas &amp; restaurants — click to filter
            </CardDescription>
          </div>

          {selectedVenue && onSelectVenue && (
            <Button
              type="button"
              variant="secondary"
              size="xs"
              onClick={() => onSelectVenue(null)}
              className="shrink-0 gap-1"
            >
              <span className="max-w-[140px] truncate">{selectedVenue}</span>
              <X className="h-3 w-3" />
            </Button>
          )}
        </div>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-2.5">
            {Array.from({ length: 4 }).map((_, idx) => (
              <Skeleton key={idx} className="h-12 w-full rounded-lg" />
            ))}
          </div>
        ) : venues.length === 0 ? (
          <div className="flex h-52 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <MapPin className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No venue metadata yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Venue rankings appear once District movie, concert, or dining
              confirmations are synced.
            </p>
          </div>
        ) : (
          <div className="space-y-1.5">
            {visibleVenues.map((venue, idx) => {
              const isSelected =
                selectedVenue?.toLowerCase() === venue.venue.toLowerCase();
              const barPct =
                topSpend > 0
                  ? Math.max(6, Math.round((venue.total_spend / topSpend) * 100))
                  : 0;

              return (
                <button
                  key={venue.venue}
                  type="button"
                  onClick={() =>
                    onSelectVenue?.(isSelected ? null : venue.venue)
                  }
                  aria-pressed={isSelected}
                  className={cn(
                    "w-full rounded-lg border px-3 py-2 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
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
                          {venue.venue}
                        </p>
                        <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                          {venue.booking_count}{" "}
                          {venue.booking_count === 1 ? "booking" : "bookings"}
                          {venue.ticket_count > 0
                            ? ` · ${venue.ticket_count} ${
                                venue.ticket_count === 1 ? "ticket" : "tickets"
                              }`
                            : ""}
                          {venue.convenience_fees > 0
                            ? ` · ${formatINR(venue.convenience_fees)} conv. fees`
                            : ""}
                        </p>
                      </div>
                    </div>

                    <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                      {formatINR(venue.total_spend)}
                    </span>
                  </div>

                  <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${barPct}%`,
                        backgroundColor: accentColor,
                        opacity: isSelected ? 1 : 0.78,
                      }}
                    />
                  </div>
                </button>
              );
            })}

            {venues.length > 5 && (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={() => setShowAll((prev) => !prev)}
                className="w-full gap-1 text-muted-foreground hover:text-foreground"
              >
                {showAll ? (
                  <>
                    <span>Show top 5</span>
                    <ChevronUp className="h-3.5 w-3.5" />
                  </>
                ) : (
                  <>
                    <span>Show all {venues.length} venues</span>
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
