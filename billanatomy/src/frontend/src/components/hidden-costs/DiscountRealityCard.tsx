"use client";

import { Scale } from "lucide-react";

import { Badge } from "@/components/ui/badge";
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
import type { DiscountRealitySummary } from "@/types";

interface DiscountRealityCardProps {
  discountReality?: DiscountRealitySummary;
  totalTaxes?: number;
  totalTips?: number;
  isLoading?: boolean;
  className?: string;
}

export function DiscountRealityCard({
  discountReality,
  totalTaxes = 0,
  totalTips = 0,
  isLoading = false,
  className,
}: DiscountRealityCardProps) {
  const totalDiscounts = discountReality?.total_discounts ?? 0;
  const couponDiscounts = discountReality?.coupon_discounts ?? 0;
  const cashback = discountReality?.cashback ?? 0;
  const otherDiscounts = discountReality?.other_discounts ?? 0;
  const itemizedSum = couponDiscounts + cashback + otherDiscounts;
  const uncategorizedDiscounts = Math.max(
    0,
    Number((totalDiscounts - itemizedSum).toFixed(2))
  );
  const totalFees = discountReality?.total_hidden_fees ?? 0;
  const netImpact = discountReality?.net_impact ?? 0;
  const feesExceeded = Boolean(discountReality?.fees_exceeded_discounts);
  const hasMultipleDiscountKinds =
    cashback > 0 || otherDiscounts > 0 || (couponDiscounts > 0 && uncategorizedDiscounts > 0.01);

  const comparisonMax = Math.max(totalDiscounts, totalFees, 1);
  const discountsBarPct =
    totalDiscounts > 0 ? Math.max(3, (totalDiscounts / comparisonMax) * 100) : 0;
  const feesBarPct =
    totalFees > 0 ? Math.max(3, (totalFees / comparisonMax) * 100) : 0;

  return (
    <Card id="discount-reality-check" className={className}>
      <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            <Scale className="h-4 w-4 text-muted-foreground" />
            <span>Discount reality check</span>
          </CardTitle>
          <CardDescription>
            Did coupons and cashback actually beat the platform fees added at
            checkout?
          </CardDescription>
        </div>

        {!isLoading && (totalDiscounts > 0 || totalFees > 0) && (
          <Badge
            variant="outline"
            className={cn(
              "w-fit shrink-0 text-xs font-medium",
              feesExceeded
                ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300"
                : "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
            )}
          >
            {feesExceeded
              ? "Fees exceeded savings"
              : netImpact > 0
                ? "Net savings positive"
                : "Break-even"}
          </Badge>
        )}
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-5 w-full" />
            <Skeleton className="h-5 w-full" />
            <Skeleton className="h-px w-full" />
            <Skeleton className="h-7 w-full" />
          </div>
        ) : (
          <div className="space-y-5">
            {/* Clean comparison ledger matching the Hidden Costs mockup */}
            <div className="space-y-2.5 text-sm">
              <div className="flex items-baseline justify-between gap-4">
                <span className="text-muted-foreground">
                  {hasMultipleDiscountKinds
                    ? "Coupons, cashback & discounts saved you"
                    : "Coupons saved you"}
                </span>
                <span className="font-semibold tabular-nums text-foreground">
                  {formatINR(totalDiscounts, { showDecimals: true })}
                </span>
              </div>

              {hasMultipleDiscountKinds && (
                <div className="ml-3 space-y-1 border-l border-border pl-3 text-xs text-muted-foreground">
                  {couponDiscounts > 0 && (
                    <div className="flex items-baseline justify-between gap-4">
                      <span>Coupons</span>
                      <span className="tabular-nums">
                        {formatINR(couponDiscounts, { showDecimals: true })}
                      </span>
                    </div>
                  )}
                  {cashback > 0 && (
                    <div className="flex items-baseline justify-between gap-4">
                      <span>Cashback</span>
                      <span className="tabular-nums">
                        {formatINR(cashback, { showDecimals: true })}
                      </span>
                    </div>
                  )}
                  {otherDiscounts + uncategorizedDiscounts > 0.01 && (
                    <div className="flex items-baseline justify-between gap-4">
                      <span>Other discounts</span>
                      <span className="tabular-nums">
                        {formatINR(otherDiscounts + uncategorizedDiscounts, {
                          showDecimals: true,
                        })}
                      </span>
                    </div>
                  )}
                </div>
              )}

              <div className="flex items-baseline justify-between gap-4">
                <span className="text-muted-foreground">Fees added</span>
                <span className="font-semibold tabular-nums text-foreground">
                  {formatINR(totalFees, { showDecimals: true })}
                </span>
              </div>

              <Separator />

              <div className="flex items-baseline justify-between gap-4 pt-0.5">
                <span className="font-semibold text-foreground">Net</span>
                <span
                  className={cn(
                    "text-lg font-bold tracking-tight tabular-nums",
                    feesExceeded
                      ? "text-[#92400E] dark:text-amber-400"
                      : netImpact > 0
                        ? "text-emerald-600 dark:text-emerald-400"
                        : "text-foreground"
                  )}
                >
                  {feesExceeded ? "−" : netImpact > 0 ? "+" : ""}
                  {formatINR(Math.abs(netImpact), { showDecimals: true })}
                </span>
              </div>
            </div>

            {/* Visual head-to-head comparison */}
            {(totalDiscounts > 0 || totalFees > 0) && (
              <div className="space-y-2 rounded-xl border border-border/70 bg-muted/25 p-3.5">
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
                    <span>Discounts saved</span>
                    <span className="font-medium text-emerald-700 dark:text-emerald-400">
                      {formatINR(totalDiscounts)}
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-emerald-600 transition-all duration-300"
                      style={{ width: `${discountsBarPct}%` }}
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[11px] text-muted-foreground tabular-nums">
                    <span>Hidden fees added</span>
                    <span className="font-medium text-[#92400E] dark:text-amber-400">
                      {formatINR(totalFees)}
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full bg-[#92400E] transition-all duration-300 dark:bg-amber-600"
                      style={{ width: `${feesBarPct}%` }}
                    />
                  </div>
                </div>
              </div>
            )}

            {(totalTaxes > 0 || totalTips > 0) && (
              <p className="text-xs text-muted-foreground tabular-nums">
                Tracked separately from hidden platform fees:{" "}
                {[
                  totalTaxes > 0
                    ? `${formatINR(totalTaxes, { showDecimals: true })} taxes & GST`
                    : null,
                  totalTips > 0
                    ? `${formatINR(totalTips, { showDecimals: true })} tips`
                    : null,
                ]
                  .filter(Boolean)
                  .join(" · ")}
                .
              </p>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
