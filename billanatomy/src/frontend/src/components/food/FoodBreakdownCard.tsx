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
import type { CostSplitItem, MerchantStatItem } from "@/types";

interface FoodBreakdownCardProps {
  costSplit?: CostSplitItem[];
  topRestaurants?: MerchantStatItem[];
  totalDiscounts?: number;
  totalHiddenFees?: number;
  netFeeImpact?: number;
  selectedRestaurant?: string | null;
  onSelectRestaurant?: (restaurant: string | null) => void;
  baseColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function FoodBreakdownCard({
  costSplit = [],
  topRestaurants = [],
  totalDiscounts = 0,
  totalHiddenFees = 0,
  netFeeImpact = 0,
  selectedRestaurant = null,
  onSelectRestaurant,
  baseColor = "#0D9488",
  isLoading = false,
  className,
}: FoodBreakdownCardProps) {
  const [showAllRestaurants, setShowAllRestaurants] = useState(false);

  const topSpend = topRestaurants[0]?.total_spend ?? 0;
  const visibleRestaurants = showAllRestaurants
    ? topRestaurants
    : topRestaurants.slice(0, 5);

  return (
    <Card id="food-cost-split" className={className}>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base font-semibold">
          <PieChart className="h-4 w-4 text-muted-foreground" />
          <span>Where your money went</span>
        </CardTitle>
        <CardDescription>
          Gross split across food items, delivery, platform fees, packaging, taxes, and tips
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-5">
        <CostSplitStack
          items={costSplit}
          baseLabel="Food"
          baseColor={baseColor}
          totalDiscounts={totalDiscounts}
          totalHiddenFees={totalHiddenFees}
          netFeeImpact={netFeeImpact}
          isLoading={isLoading}
          emptyMessage="No food spending recorded in this period yet."
        />

        <Separator />

        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Store className="h-4 w-4 text-muted-foreground" />
              <h3 className="text-sm font-semibold text-foreground">
                Top restaurants
              </h3>
              {topRestaurants.length > 0 && (
                <Badge
                  variant="secondary"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {topRestaurants.length}
                </Badge>
              )}
            </div>

            {selectedRestaurant && onSelectRestaurant && (
              <Button
                type="button"
                variant="secondary"
                size="xs"
                onClick={() => onSelectRestaurant(null)}
                className="gap-1"
              >
                <span className="max-w-[140px] truncate">
                  {selectedRestaurant}
                </span>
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
          ) : topRestaurants.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border bg-muted/20 px-3 py-4 text-center text-xs text-muted-foreground">
              Sync Zomato receipts or upload a food PDF invoice to rank your top
              restaurants.
            </p>
          ) : (
            <div className="space-y-1.5">
              {visibleRestaurants.map((restaurant, idx) => {
                const isSelected =
                  selectedRestaurant?.toLowerCase() ===
                  restaurant.merchant.toLowerCase();
                const barWidthPct =
                  topSpend > 0
                    ? Math.max(4, Math.round((restaurant.total_spend / topSpend) * 100))
                    : 0;

                return (
                  <button
                    key={restaurant.merchant}
                    type="button"
                    onClick={() =>
                      onSelectRestaurant?.(
                        isSelected ? null : restaurant.merchant
                      )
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
                              {restaurant.merchant}
                            </p>
                            {restaurant.avg_rating ? (
                              <StarRating
                                value={Math.round(restaurant.avg_rating)}
                                readonly
                                size="sm"
                              />
                            ) : null}
                          </div>
                          <p className="truncate text-[11px] text-muted-foreground tabular-nums">
                            {restaurant.order_count}{" "}
                            {restaurant.order_count === 1 ? "order" : "orders"} ·{" "}
                            {formatINR(restaurant.avg_order_value)} avg
                            {restaurant.total_hidden_fees > 0
                              ? ` · ${formatINR(restaurant.total_hidden_fees)} fees`
                              : ""}
                          </p>
                        </div>
                      </div>

                      <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                        {formatINR(restaurant.total_spend)}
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

              {topRestaurants.length > 5 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="xs"
                  onClick={() => setShowAllRestaurants((prev) => !prev)}
                  className="w-full gap-1 text-muted-foreground hover:text-foreground"
                >
                  {showAllRestaurants ? (
                    <>
                      <span>Show top 5</span>
                      <ChevronUp className="h-3.5 w-3.5" />
                    </>
                  ) : (
                    <>
                      <span>Show all {topRestaurants.length} restaurants</span>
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
