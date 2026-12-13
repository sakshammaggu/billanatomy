"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp, PieChart, Store, X } from "lucide-react";

import { StarRating } from "@/components/bills/StarRating";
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
import type {
  CostSplitItem,
  MerchantStatItem,
  QuickCommerceVerticalMetrics,
} from "@/types";

interface QuickCommerceBreakdownCardProps {
  costSplit?: CostSplitItem[];
  topStores?: MerchantStatItem[];
  qcInsights?: QuickCommerceVerticalMetrics | null;
  totalDiscounts?: number;
  totalHiddenFees?: number;
  netFeeImpact?: number;
  selectedStore?: string | null;
  onSelectStore?: (store: string | null) => void;
  baseColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function QuickCommerceBreakdownCard({
  costSplit = [],
  topStores = [],
  qcInsights,
  totalDiscounts = 0,
  totalHiddenFees = 0,
  netFeeImpact = 0,
  selectedStore = null,
  onSelectStore,
  baseColor = "#2563EB",
  isLoading = false,
  className,
}: QuickCommerceBreakdownCardProps) {
  const [showAllStores, setShowAllStores] = useState(false);

  const topSpend = topStores[0]?.total_spend ?? 0;
  const visibleStores = showAllStores ? topStores : topStores.slice(0, 5);

  return (
    <Card id="qc-cost-split" className={className}>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base font-semibold">
          <PieChart className="h-4 w-4 text-muted-foreground" />
          <span>Where your money went</span>
        </CardTitle>
        <CardDescription>
          Gross split across groceries, handling, small-cart, delivery, surge,
          and taxes
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-5">
        <CostSplitStack
          items={costSplit}
          baseLabel="Groceries"
          baseColor={baseColor}
          totalDiscounts={totalDiscounts}
          totalHiddenFees={totalHiddenFees}
          netFeeImpact={netFeeImpact}
          isLoading={isLoading}
          emptyMessage="No quick commerce spending recorded in this period yet."
        />

        {!isLoading && qcInsights && totalHiddenFees > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            {qcInsights.total_handling_fees > 0 && (
              <Badge variant="outline" className="font-normal tabular-nums">
                Handling: {formatINR(qcInsights.total_handling_fees, { showDecimals: true })}
              </Badge>
            )}
            {qcInsights.total_small_cart_fees > 0 && (
              <Badge
                variant="outline"
                className="border-amber-200 bg-amber-50 font-normal tabular-nums text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
              >
                Small-cart: {formatINR(qcInsights.total_small_cart_fees, { showDecimals: true })}
              </Badge>
            )}
            {qcInsights.total_delivery_fees > 0 && (
              <Badge variant="outline" className="font-normal tabular-nums">
                Delivery: {formatINR(qcInsights.total_delivery_fees, { showDecimals: true })}
              </Badge>
            )}
            {qcInsights.total_surge_fees > 0 && (
              <Badge variant="outline" className="font-normal tabular-nums">
                Surge: {formatINR(qcInsights.total_surge_fees, { showDecimals: true })}
              </Badge>
            )}
          </div>
        )}

        <Separator />

        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Store className="h-4 w-4 text-muted-foreground" />
              <h3 className="text-sm font-semibold text-foreground">
                Dark stores &amp; sellers
              </h3>
              {topStores.length > 0 && (
                <Badge
                  variant="secondary"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {topStores.length}
                </Badge>
              )}
            </div>

            {selectedStore && onSelectStore && (
              <Button
                type="button"
                variant="secondary"
                size="xs"
                onClick={() => onSelectStore(null)}
                className="gap-1"
              >
                <span className="max-w-[140px] truncate">{selectedStore}</span>
                <X className="h-3 w-3" />
              </Button>
            )}
          </div>

          {isLoading ? (
            <div className="space-y-2.5">
              {Array.from({ length: 4 }).map((_, idx) => (
                <Skeleton key={idx} className="h-12 w-full rounded-lg" />
              ))}
            </div>
          ) : topStores.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border bg-muted/20 px-3 py-4 text-center text-xs text-muted-foreground">
              Sync Blinkit receipts or upload a quick-commerce PDF to see your
              dark stores and sellers.
            </p>
          ) : (
            <div className="space-y-1.5">
              {visibleStores.map((store, idx) => {
                const isSelected =
                  selectedStore?.toLowerCase() === store.merchant.toLowerCase();
                const barWidthPct =
                  topSpend > 0
                    ? Math.max(4, Math.round((store.total_spend / topSpend) * 100))
                    : 0;

                return (
                  <button
                    key={store.merchant}
                    type="button"
                    onClick={() =>
                      onSelectStore?.(isSelected ? null : store.merchant)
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
                          <div className="flex items-center gap-2">
                            <p className="truncate text-sm font-medium text-foreground">
                              {store.merchant}
                            </p>
                            {store.avg_rating ? (
                              <StarRating
                                value={Math.round(store.avg_rating)}
                                readonly
                                size="sm"
                              />
                            ) : null}
                          </div>
                          <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                            {store.order_count}{" "}
                            {store.order_count === 1 ? "order" : "orders"} ·{" "}
                            {formatINR(store.avg_order_value)} avg
                            {store.total_hidden_fees > 0
                              ? ` · ${formatINR(store.total_hidden_fees)} fees`
                              : ""}
                          </p>
                        </div>
                      </div>

                      <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                        {formatINR(store.total_spend)}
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

              {topStores.length > 5 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  onClick={() => setShowAllStores((prev) => !prev)}
                  className="w-full gap-1 text-muted-foreground hover:text-foreground"
                >
                  {showAllStores ? (
                    <>
                      <span>Show top 5</span>
                      <ChevronUp className="h-3.5 w-3.5" />
                    </>
                  ) : (
                    <>
                      <span>Show all {topStores.length} stores</span>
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
