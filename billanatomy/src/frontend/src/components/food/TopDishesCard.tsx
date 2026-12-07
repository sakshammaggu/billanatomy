"use client";

import { UtensilsCrossed, X } from "lucide-react";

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
import type { FoodVerticalMetrics, TopItemStat } from "@/types";

interface TopDishesCardProps {
  dishes?: TopItemStat[];
  foodInsights?: FoodVerticalMetrics | null;
  selectedDish?: string | null;
  onSelectDish?: (dishName: string | null) => void;
  accentColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function TopDishesCard({
  dishes = [],
  foodInsights,
  selectedDish = null,
  onSelectDish,
  accentColor = "#0D9488",
  isLoading = false,
  className,
}: TopDishesCardProps) {
  const visibleDishes = dishes.slice(0, 6);
  const topQty = visibleDishes[0]?.total_quantity ?? 0;

  return (
    <Card className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <UtensilsCrossed className="h-4 w-4 text-muted-foreground" />
              <span>Most ordered dishes</span>
            </CardTitle>
            <CardDescription>
              Top reordered items — click any dish to filter matching food orders
            </CardDescription>
          </div>

          {selectedDish && onSelectDish && (
            <Button
              type="button"
              variant="secondary"
              size="xs"
              onClick={() => onSelectDish(null)}
              className="gap-1"
            >
              <span className="max-w-[130px] truncate">{selectedDish}</span>
              <X className="h-3 w-3" />
            </Button>
          )}
        </div>

        {foodInsights && !isLoading && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
              Avg delivery {formatINR(foodInsights.avg_delivery_fee)}
            </Badge>
            <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
              Avg fees {formatINR(foodInsights.avg_fee_per_order)}/order
            </Badge>
            <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
              Coupons on {Math.round(foodInsights.coupon_usage_pct)}% of orders
            </Badge>
          </div>
        )}
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-2.5">
            {Array.from({ length: 5 }).map((_, idx) => (
              <Skeleton key={idx} className="h-11 w-full rounded-lg" />
            ))}
          </div>
        ) : visibleDishes.length === 0 ? (
          <div className="flex h-52 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <UtensilsCrossed className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No itemized dishes yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Dishes appear here once itemized Zomato receipts or PDF invoices are
              parsed.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {visibleDishes.map((dish) => {
              const isSelected =
                selectedDish?.toLowerCase() === dish.name.toLowerCase();
              const barPct =
                topQty > 0
                  ? Math.max(8, Math.round((dish.total_quantity / topQty) * 100))
                  : 0;

              return (
                <button
                  key={dish.name}
                  type="button"
                  onClick={() => onSelectDish?.(isSelected ? null : dish.name)}
                  aria-pressed={isSelected}
                  className={cn(
                    "w-full rounded-lg border px-3 py-2 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    isSelected
                      ? "border-primary/60 bg-accent/35 ring-1 ring-primary/30"
                      : "border-border/60 bg-background hover:border-foreground/20 hover:bg-muted/40"
                  )}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-foreground">
                        {dish.name}
                      </p>
                      <p className="text-[11px] text-muted-foreground tabular-nums">
                        ×{dish.total_quantity} ordered across {dish.order_count}{" "}
                        {dish.order_count === 1 ? "order" : "orders"} ·{" "}
                        {formatINR(dish.avg_unit_price)} avg
                      </p>
                    </div>
                    <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                      {formatINR(dish.total_spend)}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full rounded-full transition-all"
                      style={{
                        width: `${barPct}%`,
                        backgroundColor: accentColor,
                        opacity: isSelected ? 1 : 0.75,
                      }}
                    />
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
