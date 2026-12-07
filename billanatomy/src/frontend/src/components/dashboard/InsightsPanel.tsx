"use client";

import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Flame,
  Lightbulb,
  PiggyBank,
  Receipt,
  Sparkles,
  Utensils,
  Zap,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { VERTICAL_META, isRouteReady } from "@/lib/constants";
import { cn, formatINR } from "@/lib/utils";
import type { AggregationResponse, FeeStatsResponse, Vertical } from "@/types";

export interface OverviewInsightItem {
  id: string;
  title: string;
  subtitle: string;
  value: string;
  tone: "warning" | "success" | "neutral" | "accent";
  icon: "food" | "surge" | "qc" | "offenders" | "savings" | "attention" | "top";
  actionLabel: string;
  filterVertical?: Vertical;
  filterNeedsAttention?: boolean;
  sortByAmount?: boolean;
}

export function deriveOverviewInsights(
  overview?: AggregationResponse,
  feeStats?: FeeStatsResponse
): OverviewInsightItem[] {
  if (!overview || overview.bill_count === 0) {
    return [];
  }

  const candidates: Array<{ priority: number; item: OverviewInsightItem }> = [];

  // 1. Food delivery & platform fees
  const foodBucket = overview.by_vertical.find((v) => v.vertical === "food");
  if (foodBucket && foodBucket.total_fees > 0) {
    candidates.push({
      priority: 90,
      item: {
        id: "food-fees",
        title: "Delivery + platform fees on food apps",
        subtitle: `Across ${foodBucket.bill_count} food ${
          foodBucket.bill_count === 1 ? "order" : "orders"
        }`,
        value: formatINR(foodBucket.total_fees),
        tone: "warning",
        icon: "food",
        actionLabel: `View ${foodBucket.bill_count} orders`,
        filterVertical: "food",
      },
    });
  }

  // 2. Surge extra on rides / overall surge
  const surgeFee = overview.by_fee_type.find((f) => f.fee_type === "surge_fee");
  const ridesBucket = overview.by_vertical.find((v) => v.vertical === "rides");
  if (surgeFee && surgeFee.amount > 0) {
    candidates.push({
      priority: 88,
      item: {
        id: "ride-surge",
        title:
          ridesBucket && ridesBucket.bill_count > 0
            ? "Surge extra on rides"
            : "Surge fees charged across orders",
        subtitle: `${Math.round(surgeFee.share_pct)}% of total hidden fees`,
        value: formatINR(surgeFee.amount),
        tone: "warning",
        icon: "surge",
        actionLabel: ridesBucket ? "View rides" : "Inspect orders",
        filterVertical: ridesBucket ? "rides" : undefined,
      },
    });
  }

  // 3. Quick commerce handling & small-cart fees
  const qcBucket = overview.by_vertical.find(
    (v) => v.vertical === "quick_commerce"
  );
  const smallCartFee = overview.by_fee_type.find(
    (f) => f.fee_type === "small_cart_fee"
  );
  if (qcBucket && qcBucket.total_fees > 0) {
    candidates.push({
      priority: 85,
      item: {
        id: "qc-fees",
        title:
          smallCartFee && smallCartFee.amount > 0
            ? "Handling & small-cart fees on quick commerce"
            : "Extra fees on quick commerce orders",
        subtitle: `Across ${qcBucket.bill_count} ${
          qcBucket.bill_count === 1 ? "order" : "orders"
        }`,
        value: formatINR(qcBucket.total_fees),
        tone: "accent",
        icon: "qc",
        actionLabel: `View ${qcBucket.bill_count} orders`,
        filterVertical: "quick_commerce",
      },
    });
  }

  // 4. Fee offenders (>25% of bill)
  if (feeStats && feeStats.biggest_offenders.length > 0) {
    const worst = feeStats.biggest_offenders[0];
    candidates.push({
      priority: 82,
      item: {
        id: "fee-offenders",
        title: "Orders where fees exceeded 25% of bill",
        subtitle: `Highest: ${
          worst.canonical_merchant || worst.merchant_name
        } (${Math.round(worst.fee_pct)}% fees)`,
        value: String(feeStats.biggest_offenders.length),
        tone: "warning",
        icon: "offenders",
        actionLabel: "Review orders",
        filterVertical:
          worst.vertical in VERTICAL_META
            ? (worst.vertical as Vertical)
            : undefined,
      },
    });
  }

  // 5. Discount reality check (discounts vs fees)
  if (
    overview.total_discounts > 0 ||
    overview.total_hidden_fees > 0
  ) {
    const net = overview.net_fee_impact;
    const feesHigher = net < 0;
    candidates.push({
      priority: 76,
      item: {
        id: "discount-reality",
        title: feesHigher
          ? "Fees exceeded coupon savings by"
          : "Net savings after hidden fees",
        subtitle: `${formatINR(overview.total_discounts)} discounts vs ${formatINR(
          overview.total_hidden_fees
        )} fees`,
        value: `${feesHigher ? "-" : "+"}${formatINR(Math.abs(net))}`,
        tone: feesHigher ? "warning" : "success",
        icon: "savings",
        actionLabel: "View orders",
        sortByAmount: true,
      },
    });
  }

  // 6. Orders missing full breakdown
  const attentionCount =
    overview.detail_coverage.totals_only_count +
    overview.detail_coverage.needs_check_count;
  if (attentionCount > 0) {
    candidates.push({
      priority: 72,
      item: {
        id: "needs-attention",
        title: "Orders needing full breakdown review",
        subtitle: `${overview.detail_coverage.totals_only_count} totals only · ${overview.detail_coverage.needs_check_count} needs check`,
        value: String(attentionCount),
        tone: "neutral",
        icon: "attention",
        actionLabel: "Filter orders",
        filterNeedsAttention: true,
      },
    });
  }

  // 7. Guaranteed fallback: top vertical
  const topVertical = overview.by_vertical[0];
  if (topVertical) {
    const meta = VERTICAL_META[topVertical.vertical as Vertical];
    candidates.push({
      priority: 50,
      item: {
        id: "top-vertical",
        title: `Largest category: ${meta?.label ?? topVertical.vertical}`,
        subtitle: `${Math.round(topVertical.share_pct)}% of spend across ${
          topVertical.bill_count
        } ${topVertical.bill_count === 1 ? "order" : "orders"}`,
        value: formatINR(topVertical.total_spend),
        tone: "accent",
        icon: "top",
        actionLabel: `View ${meta?.label ?? topVertical.vertical}`,
        filterVertical:
          topVertical.vertical in VERTICAL_META
            ? (topVertical.vertical as Vertical)
            : undefined,
      },
    });
  }

  return candidates
    .sort((a, b) => b.priority - a.priority)
    .slice(0, 3)
    .map((entry) => entry.item);
}

function renderInsightIcon(icon: OverviewInsightItem["icon"]) {
  switch (icon) {
    case "food":
      return <Utensils className="h-4 w-4" />;
    case "surge":
      return <Flame className="h-4 w-4" />;
    case "qc":
      return <Zap className="h-4 w-4" />;
    case "offenders":
      return <AlertTriangle className="h-4 w-4" />;
    case "savings":
      return <PiggyBank className="h-4 w-4" />;
    case "attention":
      return <Receipt className="h-4 w-4" />;
    default:
      return <Sparkles className="h-4 w-4" />;
  }
}

interface InsightsPanelProps {
  overview?: AggregationResponse;
  feeStats?: FeeStatsResponse;
  isLoading?: boolean;
  onSelectInsight?: (insight: OverviewInsightItem) => void;
  className?: string;
}

export function InsightsPanel({
  overview,
  feeStats,
  isLoading = false,
  onSelectInsight,
  className,
}: InsightsPanelProps) {
  const insights = deriveOverviewInsights(overview, feeStats);
  const insightsRouteReady = isRouteReady("/insights");

  return (
    <Card id="insights-panel" className={className}>
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-3">
        <div>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            <Lightbulb className="h-4 w-4 text-muted-foreground" />
            <span>Insights</span>
          </CardTitle>
          <CardDescription>
            Top findings surfaced from your synced bills and hidden fees
          </CardDescription>
        </div>

        {insightsRouteReady && (
          <Button asChild variant="ghost" size="xs" className="shrink-0 gap-1">
            <Link href="/insights">
              <span>All insights</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </Button>
        )}
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, idx) => (
              <Skeleton key={idx} className="h-14 w-full rounded-xl" />
            ))}
          </div>
        ) : insights.length === 0 ? (
          <div className="flex h-52 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <Lightbulb className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No spending insights yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Sync Gmail receipts or upload a PDF invoice to detect hidden fees,
              surge charges, and savings trends.
            </p>
          </div>
        ) : (
          <div className="space-y-2.5">
            {insights.map((insight) => {
              const valueTone =
                insight.tone === "warning"
                  ? "text-amber-700 dark:text-amber-400"
                  : insight.tone === "success"
                    ? "text-emerald-600 dark:text-emerald-400"
                    : "text-foreground";

              return (
                <button
                  key={insight.id}
                  type="button"
                  onClick={() => onSelectInsight?.(insight)}
                  className="group flex w-full items-center justify-between gap-3 rounded-xl border border-border bg-background px-3.5 py-3 text-left transition-all hover:border-foreground/20 hover:bg-muted/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-muted/50 text-muted-foreground">
                      {renderInsightIcon(insight.icon)}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-foreground">
                        {insight.title}
                      </p>
                      <p className="truncate text-xs text-muted-foreground">
                        {insight.subtitle}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <div className="text-right">
                      <p
                        className={cn(
                          "text-sm font-bold tracking-tight tabular-nums sm:text-base",
                          valueTone
                        )}
                      >
                        {insight.value}
                      </p>
                      <p className="text-[11px] text-primary group-hover:underline">
                        {insight.actionLabel} →
                      </p>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
