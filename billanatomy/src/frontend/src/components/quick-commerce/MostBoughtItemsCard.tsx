"use client";

import { useState } from "react";
import { ChevronDown, ChevronUp, Package, X } from "lucide-react";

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
import type { QuickCommerceVerticalMetrics, TopItemStat } from "@/types";

interface MostBoughtItemsCardProps {
  items?: TopItemStat[];
  qcInsights?: QuickCommerceVerticalMetrics | null;
  selectedItem?: string | null;
  onSelectItem?: (itemName: string | null) => void;
  accentColor?: string;
  isLoading?: boolean;
  className?: string;
}

export function MostBoughtItemsCard({
  items = [],
  qcInsights,
  selectedItem = null,
  onSelectItem,
  accentColor = "#2563EB",
  isLoading = false,
  className,
}: MostBoughtItemsCardProps) {
  const [showAll, setShowAll] = useState(false);

  const visibleItems = showAll ? items : items.slice(0, 6);
  const topQty = items[0]?.total_quantity ?? 0;

  return (
    <Card className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <Package className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="truncate">Most bought items</span>
              {items.length > 0 && (
                <Badge
                  variant="secondary"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {items.length}
                </Badge>
              )}
            </CardTitle>
            <CardDescription>
              Frequently restocked groceries — click to filter orders
            </CardDescription>
          </div>

          {selectedItem && onSelectItem && (
            <Button
              type="button"
              variant="secondary"
              size="xs"
              onClick={() => onSelectItem(null)}
              className="shrink-0 gap-1"
            >
              <span className="max-w-[140px] truncate">{selectedItem}</span>
              <X className="h-3 w-3" />
            </Button>
          )}
        </div>

        {qcInsights && !isLoading && (
          <div className="flex flex-wrap items-center gap-1.5 pt-1">
            <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
              {qcInsights.avg_items_per_order.toFixed(1)} items/basket avg
            </Badge>
            <Badge variant="outline" className="text-[11px] font-normal tabular-nums">
              Avg fees {formatINR(qcInsights.avg_fee_per_order)}/order
            </Badge>
            {qcInsights.total_mrp_savings > 0 && (
              <Badge
                variant="outline"
                className="border-emerald-200 bg-emerald-50 text-[11px] font-normal tabular-nums text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
              >
                Saved {formatINR(qcInsights.total_mrp_savings)} off MRP
              </Badge>
            )}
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
        ) : items.length === 0 ? (
          <div className="flex h-52 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <Package className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No itemized groceries yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Frequently purchased items appear here once itemized Blinkit PDF
              invoices or emails are parsed.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {visibleItems.map((item) => {
              const isSelected =
                selectedItem?.toLowerCase() === item.name.toLowerCase();
              const barPct =
                topQty > 0
                  ? Math.max(8, Math.round((item.total_quantity / topQty) * 100))
                  : 0;

              return (
                <button
                  key={item.name}
                  type="button"
                  onClick={() => onSelectItem?.(isSelected ? null : item.name)}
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
                        {item.name}
                      </p>
                      <p className="text-[11px] text-muted-foreground tabular-nums">
                        ×{item.total_quantity} bought across {item.order_count}{" "}
                        {item.order_count === 1 ? "order" : "orders"} ·{" "}
                        {formatINR(item.avg_unit_price)} avg
                      </p>
                    </div>
                    <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                      {formatINR(item.total_spend)}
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

            {items.length > 6 && (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                onClick={() => setShowAll((prev) => !prev)}
                className="w-full gap-1 text-muted-foreground hover:text-foreground"
              >
                {showAll ? (
                  <>
                    <span>Show top 6</span>
                    <ChevronUp className="h-3.5 w-3.5" />
                  </>
                ) : (
                  <>
                    <span>Show all {items.length} items</span>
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
