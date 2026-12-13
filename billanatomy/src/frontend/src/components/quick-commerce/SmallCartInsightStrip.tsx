"use client";

import { AlertTriangle, CheckCircle2, Info, ShoppingCart, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn, formatINR } from "@/lib/utils";
import type {
  DetailCoverageSummary,
  QuickCommerceVerticalMetrics,
} from "@/types";

interface SmallCartInsightStripProps {
  qcInsights?: QuickCommerceVerticalMetrics | null;
  detailCoverage?: DetailCoverageSummary;
  billCount?: number;
  smallCartOnly: boolean;
  onToggleSmallCart: (forceState?: boolean) => void;
  onFilterTotalsOnly?: () => void;
  isLoading?: boolean;
  className?: string;
}

export function SmallCartInsightStrip({
  qcInsights,
  detailCoverage,
  billCount = 0,
  smallCartOnly,
  onToggleSmallCart,
  onFilterTotalsOnly,
  isLoading = false,
  className,
}: SmallCartInsightStripProps) {
  if (isLoading) {
    return <Skeleton className={cn("h-20 w-full rounded-xl", className)} />;
  }

  if (billCount === 0 || !qcInsights) {
    return null;
  }

  const smallCartCount = qcInsights.small_cart_orders_count;
  const smallCartPct = qcInsights.small_cart_orders_pct;
  const totalSmallCartFees = qcInsights.total_small_cart_fees;
  const avgSmallCartFee = qcInsights.avg_small_cart_fee;
  const smallCartAvgBasket = qcInsights.small_cart_avg_basket;
  const avgBasket = qcInsights.avg_basket_size;
  const totalHandlingFees = qcInsights.total_handling_fees;
  const totalDeliveryFees = qcInsights.total_delivery_fees;
  const totalsOnlyCount = detailCoverage?.totals_only_count ?? 0;

  const hasSmallCartFees = smallCartCount > 0;

  return (
    <div
      id="qc-small-cart-insight"
      className={cn(
        "flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between",
        hasSmallCartFees
          ? "border-amber-200 bg-amber-50/70 text-amber-950 dark:border-amber-900/80 dark:bg-amber-950/30 dark:text-amber-100"
          : "border-emerald-200 bg-emerald-50/70 text-emerald-950 dark:border-emerald-900/80 dark:bg-emerald-950/30 dark:text-emerald-100",
        className
      )}
    >
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <div
          className={cn(
            "mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border",
            hasSmallCartFees
              ? "border-amber-300/80 bg-amber-100/80 text-amber-800 dark:border-amber-800 dark:bg-amber-900/50 dark:text-amber-300"
              : "border-emerald-300/80 bg-emerald-100/80 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-300"
          )}
        >
          {hasSmallCartFees ? (
            <AlertTriangle className="h-4 w-4" />
          ) : (
            <CheckCircle2 className="h-4 w-4" />
          )}
        </div>

        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm font-semibold">
              {hasSmallCartFees ? (
                <>
                  Small-cart fees added{" "}
                  <span className="tabular-nums">
                    {formatINR(totalSmallCartFees, { showDecimals: true })}
                  </span>{" "}
                  across {smallCartCount}/{billCount}{" "}
                  {billCount === 1 ? "order" : "orders"} (
                  {Math.round(smallCartPct)}%)
                </>
              ) : (
                <>
                  Zero small-cart fees paid across {billCount}{" "}
                  {billCount === 1 ? "order" : "orders"}
                </>
              )}
            </p>
            {totalsOnlyCount > 0 && onFilterTotalsOnly && (
              <button
                type="button"
                onClick={onFilterTotalsOnly}
                className="inline-flex items-center gap-1 rounded-full border border-current/20 bg-background/70 px-2 py-0.5 text-[11px] font-medium hover:bg-background"
              >
                <Info className="h-3 w-3" />
                <span>
                  {totalsOnlyCount} totals-only{" "}
                  {totalsOnlyCount === 1 ? "order lacks" : "orders lack"} item &amp;
                  fee breakdown
                </span>
              </button>
            )}
          </div>

          <p className="text-xs opacity-90">
            {hasSmallCartFees ? (
              <>
                Small-cart baskets averaged{" "}
                <strong className="tabular-nums">
                  {formatINR(smallCartAvgBasket)}
                </strong>{" "}
                (vs {formatINR(avgBasket)} overall) with an average{" "}
                <strong className="tabular-nums">
                  {formatINR(avgSmallCartFee, { showDecimals: true })}
                </strong>{" "}
                cart surcharge. Batching top-up runs above ₹199 avoids recurring
                small-cart charges.
              </>
            ) : (
              <>
                Your basket sizes stayed clear of small-cart thresholds. Extra
                charges total {formatINR(totalHandlingFees)} in handling and{" "}
                {formatINR(totalDeliveryFees)} in delivery fees.
              </>
            )}
          </p>

          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {hasSmallCartFees && (
              <Badge
                variant="outline"
                className="border-amber-300/80 bg-background/75 text-[11px] font-normal tabular-nums text-amber-900 dark:border-amber-800 dark:text-amber-200"
              >
                Handling: {formatINR(totalHandlingFees)}
              </Badge>
            )}
            {hasSmallCartFees && totalDeliveryFees > 0 && (
              <Badge
                variant="outline"
                className="border-amber-300/80 bg-background/75 text-[11px] font-normal tabular-nums text-amber-900 dark:border-amber-800 dark:text-amber-200"
              >
                Delivery: {formatINR(totalDeliveryFees)}
              </Badge>
            )}
            {qcInsights.total_mrp_savings > 0 && (
              <Badge
                variant="outline"
                className="border-emerald-300/80 bg-background/75 text-[11px] font-normal tabular-nums text-emerald-800 dark:border-emerald-800 dark:text-emerald-300"
              >
                MRP savings: {formatINR(qcInsights.total_mrp_savings)}
              </Badge>
            )}
          </div>
        </div>
      </div>

      {hasSmallCartFees && (
        <div className="shrink-0">
          <Button
            type="button"
            size="sm"
            variant={smallCartOnly ? "default" : "outline"}
            onClick={() => onToggleSmallCart(!smallCartOnly)}
            className={cn(
              "gap-1.5",
              !smallCartOnly &&
                "border-amber-300 bg-background/90 text-amber-900 hover:bg-background dark:border-amber-800 dark:text-amber-200"
            )}
          >
            {smallCartOnly ? (
              <>
                <span>Small-cart filter active</span>
                <X className="h-3.5 w-3.5" />
              </>
            ) : (
              <>
                <ShoppingCart className="h-3.5 w-3.5" />
                <span>
                  View {smallCartCount} small-cart{" "}
                  {smallCartCount === 1 ? "order" : "orders"}
                </span>
              </>
            )}
          </Button>
        </div>
      )}
    </div>
  );
}
