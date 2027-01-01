"use client";

import { AlertTriangle, ChevronRight } from "lucide-react";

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
import { getHiddenFeeMeta, getServiceMeta, VERTICAL_META } from "@/lib/constants";
import { cn, formatBillDisplayDate, formatINR } from "@/lib/utils";
import type { FeeOffenderBill, Vertical } from "@/types";

const THRESHOLD_OPTIONS = [15, 25, 35] as const;

interface BiggestOffendersCardProps {
  offenders: FeeOffenderBill[];
  totalCount: number;
  thresholdPct: number;
  onChangeThreshold: (nextThreshold: number) => void;
  expandedLimit: boolean;
  onToggleExpandLimit: () => void;
  selectedBillId: string | null;
  onSelectBill: (billId: string) => void;
  isLoading?: boolean;
  className?: string;
}

export function BiggestOffendersCard({
  offenders,
  totalCount,
  thresholdPct,
  onChangeThreshold,
  expandedLimit,
  onToggleExpandLimit,
  selectedBillId,
  onSelectBill,
  isLoading = false,
  className,
}: BiggestOffendersCardProps) {
  const effectiveTotal = Math.max(totalCount, offenders.length);
  const isTruncated = effectiveTotal > offenders.length;

  return (
    <Card id="biggest-offenders" className={className}>
      <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            <AlertTriangle className="h-4 w-4 text-amber-700 dark:text-amber-400" />
            <span>Biggest offenders</span>
            {!isLoading && (
              <Badge
                variant="secondary"
                className="h-5 px-2 text-[11px] font-medium tabular-nums"
              >
                {effectiveTotal}
              </Badge>
            )}
          </CardTitle>
          <CardDescription>
            Orders where hidden fees are {thresholdPct}%+ of total paid, sorted
            by fee share
          </CardDescription>
        </div>

        <div
          className="inline-flex shrink-0 items-center rounded-lg border border-border bg-muted/40 p-0.5"
          role="group"
          aria-label="Fee percentage threshold"
        >
          {THRESHOLD_OPTIONS.map((opt) => (
            <button
              key={opt}
              type="button"
              onClick={() => onChangeThreshold(opt)}
              aria-pressed={thresholdPct === opt}
              className={cn(
                "rounded-md px-2 py-1 text-[11px] font-medium tabular-nums transition-colors",
                thresholdPct === opt
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              ≥{opt}%
            </button>
          ))}
        </div>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-2.5">
            {Array.from({ length: 4 }).map((_, idx) => (
              <Skeleton key={idx} className="h-14 w-full rounded-lg" />
            ))}
          </div>
        ) : offenders.length === 0 ? (
          <div className="flex h-56 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <p className="text-sm font-medium text-foreground">
              No orders at or above {thresholdPct}% fees
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              {thresholdPct > 15
                ? "Try lowering the threshold to inspect moderate fee orders."
                : "Your captured orders in this period kept hidden fees low."}
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {offenders.map((offender) => {
              const serviceMeta = getServiceMeta(offender.source_service);
              const verticalMeta = VERTICAL_META[offender.vertical as Vertical];
              const dotColor =
                serviceMeta?.color ?? verticalMeta?.color ?? "#A3A3A3";
              const displayName =
                offender.canonical_merchant || offender.merchant_name;
              const topFeeMeta = offender.top_fee_type
                ? getHiddenFeeMeta(offender.top_fee_type)
                : null;
              const isSevere = offender.fee_pct >= 35;
              const isSelected = selectedBillId === offender.bill_id;

              return (
                <button
                  key={offender.bill_id}
                  type="button"
                  onClick={() => onSelectBill(offender.bill_id)}
                  className={cn(
                    "group flex w-full items-center justify-between gap-3 rounded-lg border px-3 py-2.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    isSelected
                      ? "border-primary/60 bg-accent/30 ring-1 ring-primary/30"
                      : "border-border/70 bg-background hover:border-foreground/20 hover:bg-muted/40"
                  )}
                >
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center gap-2">
                      <span
                        className="h-2 w-2 shrink-0 rounded-full border border-black/10"
                        style={{ backgroundColor: dotColor }}
                        aria-hidden="true"
                      />
                      <span className="truncate text-sm font-medium text-foreground">
                        {displayName}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 pl-4 text-[11px] text-muted-foreground tabular-nums">
                      <span>{serviceMeta?.label ?? offender.source_service}</span>
                      <span aria-hidden="true">·</span>
                      <span>
                        {formatBillDisplayDate(offender.order_date, {
                          hasTime: offender.order_date_has_time !== false,
                          variant: "short",
                        })}
                      </span>
                      {topFeeMeta && offender.top_fee_amount > 0 && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span className="text-foreground/80">
                            Top: {topFeeMeta.shortLabel}{" "}
                            {formatINR(offender.top_fee_amount)}
                          </span>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <div className="text-right tabular-nums">
                      <Badge
                        variant="outline"
                        className={cn(
                          "h-5 px-1.5 py-0 text-[11px] font-bold",
                          isSevere
                            ? "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
                            : "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-300"
                        )}
                      >
                        {offender.fee_pct.toFixed(1)}%
                      </Badge>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        {formatINR(offender.hidden_fees_total)} of{" "}
                        {formatINR(offender.total_paid)}
                      </p>
                    </div>
                    <ChevronRight className="h-4 w-4 text-muted-foreground/60 transition-transform group-hover:translate-x-0.5" />
                  </div>
                </button>
              );
            })}

            {(isTruncated || (expandedLimit && effectiveTotal > 10)) && (
              <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
                <span className="tabular-nums">
                  Showing {offenders.length} of {effectiveTotal} offending orders
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  onClick={onToggleExpandLimit}
                >
                  {expandedLimit ? "Show top 10" : "Show up to 50"}
                </Button>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
