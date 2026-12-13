"use client";

import { useState } from "react";
import { Percent, Ticket } from "lucide-react";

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
import {
  cn,
  formatBillDisplayDate,
  formatEventTypeLabel,
  formatINR,
} from "@/lib/utils";
import type { EventBookingFeeItem, EventsVerticalMetrics } from "@/types";

type FeeSortMode = "amount" | "pct";

interface ConvenienceFeeCardProps {
  eventsInsights?: EventsVerticalMetrics | null;
  selectedBillId?: string | null;
  onSelectBooking?: (billId: string) => void;
  isLoading?: boolean;
  className?: string;
}

export function ConvenienceFeeCard({
  eventsInsights,
  selectedBillId = null,
  onSelectBooking,
  isLoading = false,
  className,
}: ConvenienceFeeCardProps) {
  const [sortMode, setSortMode] = useState<FeeSortMode>("amount");

  const breakdown: EventBookingFeeItem[] = eventsInsights?.booking_fee_breakdown
    ? [...eventsInsights.booking_fee_breakdown].sort((a, b) =>
        sortMode === "pct"
          ? b.fee_pct - a.fee_pct || b.convenience_fee - a.convenience_fee
          : b.convenience_fee - a.convenience_fee || b.fee_pct - a.fee_pct
      )
    : [];

  const totalBookings = eventsInsights?.total_bookings ?? 0;
  const bookingsWithFee = eventsInsights?.bookings_with_conv_fee_count ?? 0;
  const maxFee = eventsInsights?.max_convenience_fee ?? 0;
  const avgFee = eventsInsights?.avg_convenience_fee ?? 0;
  const feePctOfSpend = eventsInsights?.convenience_fee_pct_of_spend ?? 0;
  const visibleRows = breakdown.slice(0, 6);
  const topFeeVal = visibleRows[0]?.convenience_fee ?? 0;

  return (
    <Card id="events-convenience-fees" className={cn("flex flex-col justify-between", className)}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Percent className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">Convenience fee analysis</span>
            </CardTitle>
            <CardDescription>
              Per-booking platform surcharge &amp; GST impact — click a row to inspect
            </CardDescription>
          </div>

          {breakdown.length > 1 && (
            <div className="inline-flex shrink-0 rounded-lg border border-border bg-muted/40 p-0.5">
              <Button
                type="button"
                size="xs"
                variant={sortMode === "amount" ? "secondary" : "ghost"}
                onClick={() => setSortMode("amount")}
              >
                Highest ₹
              </Button>
              <Button
                type="button"
                size="xs"
                variant={sortMode === "pct" ? "secondary" : "ghost"}
                onClick={() => setSortMode("pct")}
              >
                Highest %
              </Button>
            </div>
          )}
        </div>

        {!isLoading && totalBookings > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            <Badge
              variant="outline"
              className="border-amber-200 bg-amber-50 text-[11px] font-normal tabular-nums text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
            >
              {bookingsWithFee}/{totalBookings} bookings charged fee
            </Badge>
            <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
              Avg {formatINR(avgFee, { showDecimals: true })}/booking (
              {feePctOfSpend.toFixed(1)}%)
            </Badge>
            {maxFee > 0 && (
              <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
                Peak {formatINR(maxFee, { showDecimals: true })}
              </Badge>
            )}
          </div>
        )}
      </CardHeader>

      <CardContent className="flex-1">
        {isLoading ? (
          <div className="space-y-2.5">
            {Array.from({ length: 4 }).map((_, idx) => (
              <Skeleton key={idx} className="h-14 w-full rounded-lg" />
            ))}
          </div>
        ) : visibleRows.length === 0 ? (
          <div className="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <Ticket className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No event bookings captured yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Once District confirmations and Ticketnew charges invoices are
              synced, per-booking convenience fees appear here.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {visibleRows.map((row) => {
              const isSelected = selectedBillId === row.bill_id;
              const barPct =
                sortMode === "pct"
                  ? Math.min(100, Math.max(row.fee_pct > 0 ? 6 : 0, row.fee_pct * 4))
                  : topFeeVal > 0 && row.convenience_fee > 0
                    ? Math.max(6, Math.round((row.convenience_fee / topFeeVal) * 100))
                    : 0;

              return (
                <button
                  key={row.bill_id}
                  type="button"
                  onClick={() => onSelectBooking?.(row.bill_id)}
                  className={cn(
                    "w-full rounded-lg border px-3 py-2.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    isSelected
                      ? "border-primary/60 bg-accent/35 ring-1 ring-primary/30"
                      : "border-border/60 bg-background hover:border-foreground/20 hover:bg-muted/40"
                  )}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <p className="truncate text-sm font-medium text-foreground">
                          {row.merchant_name}
                        </p>
                        <Badge
                          variant="secondary"
                          className="h-4 px-1.5 py-0 text-[10px] font-normal"
                        >
                          {formatEventTypeLabel(row.event_type)}
                        </Badge>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-muted-foreground tabular-nums">
                        {formatBillDisplayDate(row.order_date, {
                          hasTime: row.order_date_has_time !== false,
                          variant: "short",
                        })}
                        {row.venue ? ` · ${row.venue}` : ""}
                        {row.ticket_count > 0
                          ? ` · ${row.ticket_count} ${
                              row.ticket_count === 1 ? "ticket" : "tickets"
                            }`
                          : ""}
                      </p>
                    </div>

                    <div className="shrink-0 text-right tabular-nums">
                      <p
                        className={cn(
                          "text-sm font-semibold",
                          row.convenience_fee > 0
                            ? "text-amber-700 dark:text-amber-400"
                            : "text-emerald-600 dark:text-emerald-400"
                        )}
                      >
                        {row.convenience_fee > 0
                          ? formatINR(row.convenience_fee, { showDecimals: true })
                          : "₹0 fee"}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {row.convenience_fee > 0
                          ? `${row.fee_pct.toFixed(1)}% of ${formatINR(row.total_paid)}`
                          : `of ${formatINR(row.total_paid)}`}
                        {row.taxes > 0 ? ` · +${formatINR(row.taxes)} tax` : ""}
                      </p>
                    </div>
                  </div>

                  {barPct > 0 && (
                    <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full bg-amber-600 transition-all dark:bg-amber-500"
                        style={{ width: `${barPct}%` }}
                      />
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
