"use client";

import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { FEE_TYPE_COLORS } from "@/lib/constants";
import { cn, formatINR } from "@/lib/utils";
import type { CostSplitItem } from "@/types";

interface CostSplitMeta {
  shortLabel: string;
  color: string;
}

function getComponentMeta(
  component: string,
  fallbackLabel: string,
  baseLabel: string,
  baseColor: string
): CostSplitMeta {
  switch (component) {
    case "base_items":
      return { shortLabel: baseLabel, color: baseColor };
    case "delivery_fee":
      return { shortLabel: "Delivery", color: FEE_TYPE_COLORS.delivery };
    case "platform_fee":
      return {
        shortLabel: "Platform",
        color:
          baseColor.toLowerCase() === FEE_TYPE_COLORS.platform.toLowerCase()
            ? "#F59E0B"
            : FEE_TYPE_COLORS.platform,
      };
    case "packaging_fee":
      return { shortLabel: "Packaging", color: "#EA580C" };
    case "surge_fee":
      return { shortLabel: "Surge", color: FEE_TYPE_COLORS.surge };
    case "convenience_fee":
      return { shortLabel: "Convenience", color: FEE_TYPE_COLORS.convenience };
    case "handling_fee":
      return { shortLabel: "Handling", color: FEE_TYPE_COLORS.handling };
    case "shipping_fee":
      return { shortLabel: "Shipping", color: FEE_TYPE_COLORS.shipping };
    case "small_cart_fee":
      return { shortLabel: "Small cart", color: "#D97706" };
    case "other_charges":
      return { shortLabel: fallbackLabel, color: "#78716C" };
    case "taxes":
      return {
        shortLabel: "Taxes",
        color:
          baseColor.toLowerCase() === "#2563eb" ? "#0891B2" : "#2563EB",
      };
    case "tip":
      return { shortLabel: "Tip", color: "#64748B" };
    default:
      return { shortLabel: fallbackLabel, color: "#A3A3A3" };
  }
}

interface CostSplitStackProps {
  items?: CostSplitItem[];
  baseLabel?: string;
  baseColor?: string;
  totalDiscounts?: number;
  totalHiddenFees?: number;
  netFeeImpact?: number;
  isLoading?: boolean;
  emptyMessage?: string;
  className?: string;
}

export function CostSplitStack({
  items = [],
  baseLabel = "Items",
  baseColor = "#0D9488",
  totalDiscounts = 0,
  totalHiddenFees = 0,
  netFeeImpact = 0,
  isLoading = false,
  emptyMessage = "No cost breakdown available for this timeframe yet.",
  className,
}: CostSplitStackProps) {
  if (isLoading) {
    return (
      <div className={cn("space-y-3", className)}>
        <Skeleton className="h-4 w-full rounded-full" />
        <div className="flex flex-wrap gap-3">
          {Array.from({ length: 4 }).map((_, idx) => (
            <Skeleton key={idx} className="h-4 w-24" />
          ))}
        </div>
      </div>
    );
  }

  const nonZeroItems = items.filter((item) => item.amount > 0);
  if (nonZeroItems.length === 0) {
    return (
      <div className={cn("space-y-2", className)}>
        <div className="h-3.5 w-full rounded-full bg-muted" />
        <p className="text-xs text-muted-foreground">{emptyMessage}</p>
      </div>
    );
  }

  const hasDiscountOrFeeNote = totalDiscounts > 0 || totalHiddenFees > 0;
  const feesHigher = netFeeImpact < 0;

  return (
    <div className={cn("space-y-3", className)}>
      <div
        className="flex h-4 w-full overflow-hidden rounded-full bg-muted p-0.5 ring-1 ring-border/60"
        role="group"
        aria-label="Cost breakdown bar"
      >
        {nonZeroItems.map((item) => {
          const meta = getComponentMeta(
            item.component,
            item.label,
            baseLabel,
            baseColor
          );
          const shareLabel =
            item.share_pct >= 1
              ? `${Math.round(item.share_pct)}%`
              : `${item.share_pct.toFixed(1)}%`;

          return (
            <Tooltip key={item.component}>
              <TooltipTrigger asChild>
                <div
                  tabIndex={0}
                  role="img"
                  aria-label={`${meta.shortLabel}: ${formatINR(item.amount, {
                    showDecimals: true,
                  })} (${shareLabel})`}
                  style={{
                    width: `${Math.max(item.share_pct, 1.5)}%`,
                    backgroundColor: meta.color,
                  }}
                  className="h-full min-w-[6px] transition-opacity first:rounded-l-full last:rounded-r-full hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </TooltipTrigger>
              <TooltipContent side="top" className="space-y-0.5 text-xs">
                <p className="font-semibold">
                  {item.component === "base_items" ? baseLabel : item.label} ·{" "}
                  {shareLabel}
                </p>
                <p className="tabular-nums">
                  {formatINR(item.amount, { showDecimals: true })}
                </p>
              </TooltipContent>
            </Tooltip>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
        {nonZeroItems.map((item) => {
          const meta = getComponentMeta(
            item.component,
            item.label,
            baseLabel,
            baseColor
          );
          const shareDisplay =
            item.share_pct >= 1
              ? `${Math.round(item.share_pct)}%`
              : `${item.share_pct.toFixed(1)}%`;

          return (
            <span
              key={item.component}
              className="inline-flex items-center gap-1.5"
            >
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: meta.color }}
                aria-hidden="true"
              />
              <span className="font-medium text-foreground">
                {meta.shortLabel}
              </span>
              <span className="tabular-nums text-muted-foreground">
                {shareDisplay}
              </span>
              <span className="hidden text-[11px] tabular-nums text-muted-foreground sm:inline">
                ({formatINR(item.amount)})
              </span>
            </span>
          );
        })}
      </div>

      {hasDiscountOrFeeNote && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/70 bg-muted/35 px-3 py-2 text-xs">
          <span className="text-muted-foreground">
            {totalDiscounts > 0 ? (
              <>
                Discounts saved{" "}
                <strong className="font-semibold tabular-nums text-emerald-600 dark:text-emerald-400">
                  {formatINR(totalDiscounts)}
                </strong>{" "}
                vs{" "}
                <strong className="font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                  {formatINR(totalHiddenFees)}
                </strong>{" "}
                in extra fees
              </>
            ) : (
              <>
                Extra fees added{" "}
                <strong className="font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                  {formatINR(totalHiddenFees)}
                </strong>{" "}
                with no coupon offsets
              </>
            )}
          </span>
          <Badge
            variant="outline"
            className={cn(
              "text-[11px] font-medium tabular-nums",
              feesHigher
                ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
                : "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
            )}
          >
            Net {netFeeImpact >= 0 ? "+" : "-"}
            {formatINR(Math.abs(netFeeImpact))}
          </Badge>
        </div>
      )}
    </div>
  );
}
