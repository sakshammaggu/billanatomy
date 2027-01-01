"use client";

import { useState } from "react";
import { Layers } from "lucide-react";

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
import { FEE_TYPE_COLORS, getHiddenFeeMeta } from "@/lib/constants";
import { cn, formatINR } from "@/lib/utils";
import type { FeeBreakdownItem } from "@/types";

interface FeeDisplayRow {
  key: string;
  label: string;
  amount: number;
  sharePct: number;
  billCount: number | null;
  color: string;
  filterableFeeType: string | null;
}

interface FeeByTypeCardProps {
  items: FeeBreakdownItem[];
  totalHiddenFees: number;
  selectedFeeType: string | null;
  onSelectFeeType: (feeType: string | null) => void;
  isLoading?: boolean;
  className?: string;
}

export function FeeByTypeCard({
  items,
  totalHiddenFees,
  selectedFeeType,
  onSelectFeeType,
  isLoading = false,
  className,
}: FeeByTypeCardProps) {
  const [combineHandlingPlatform, setCombineHandlingPlatform] = useState(false);

  const handlingItem = items.find((i) => i.fee_type === "handling_fee");
  const platformItem = items.find((i) => i.fee_type === "platform_fee");
  const canCombine = Boolean(handlingItem && platformItem);
  const useCombined = canCombine && combineHandlingPlatform;

  const displayRows: FeeDisplayRow[] = (() => {
    if (!useCombined) {
      return items.map((item) => {
        const meta = getHiddenFeeMeta(item.fee_type);
        return {
          key: item.fee_type,
          label: meta.shortLabel,
          amount: item.amount,
          sharePct: item.share_pct,
          billCount:
            typeof item.bill_count === "number" ? item.bill_count : null,
          color: meta.color,
          filterableFeeType: item.fee_type,
        };
      });
    }

    const others = items.filter(
      (i) => i.fee_type !== "handling_fee" && i.fee_type !== "platform_fee"
    );
    const combinedAmount = Number(
      ((handlingItem?.amount ?? 0) + (platformItem?.amount ?? 0)).toFixed(2)
    );
    const combinedShare =
      totalHiddenFees > 0
        ? Math.min(100, (combinedAmount / totalHiddenFees) * 100)
        : 0;

    const merged: FeeDisplayRow[] = others.map((item) => {
      const meta = getHiddenFeeMeta(item.fee_type);
      return {
        key: item.fee_type,
        label: meta.shortLabel,
        amount: item.amount,
        sharePct: item.share_pct,
        billCount: typeof item.bill_count === "number" ? item.bill_count : null,
        color: meta.color,
        filterableFeeType: item.fee_type,
      };
    });

    merged.push({
      key: "handling_plus_platform",
      label: "Handling + platform",
      amount: combinedAmount,
      sharePct: combinedShare,
      billCount: null,
      color: FEE_TYPE_COLORS.platform,
      filterableFeeType: null,
    });

    return merged.sort((a, b) => b.amount - a.amount);
  })();

  const maxAmount = displayRows.reduce((max, r) => Math.max(max, r.amount), 0);

  return (
    <Card id="hidden-costs-by-type" className={className}>
      <CardHeader className="flex flex-row items-start justify-between gap-3 pb-3">
        <div>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            <Layers className="h-4 w-4 text-muted-foreground" />
            <span>By fee type</span>
          </CardTitle>
          <CardDescription>
            Click any fee bar to filter matching orders below
          </CardDescription>
        </div>

        {canCombine && (
          <Button
            type="button"
            variant={useCombined ? "secondary" : "ghost"}
            size="xs"
            onClick={() => setCombineHandlingPlatform((prev) => !prev)}
            className="shrink-0 text-[11px]"
          >
            {useCombined ? "Split handling/platform" : "Group handling + platform"}
          </Button>
        )}
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-4">
            {Array.from({ length: 5 }).map((_, idx) => (
              <div key={idx} className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <Skeleton className="h-4 w-24" />
                  <Skeleton className="h-4 w-16" />
                </div>
                <Skeleton className="h-2.5 w-full rounded-full" />
              </div>
            ))}
          </div>
        ) : displayRows.length === 0 ? (
          <div className="flex h-48 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <p className="text-sm font-medium text-foreground">
              No hidden fees recorded
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Orders in this period have ₹0 in delivery, surge, handling,
              platform, convenience, or shipping fees.
            </p>
          </div>
        ) : (
          <div className="space-y-3.5">
            {displayRows.map((row) => {
              const barWidthPct =
                maxAmount > 0 ? Math.max(4, (row.amount / maxAmount) * 100) : 0;
              const isSelected =
                row.filterableFeeType !== null &&
                selectedFeeType === row.filterableFeeType;
              const isInteractive = row.filterableFeeType !== null;

              const inner = (
                <>
                  <div className="flex items-baseline justify-between gap-3">
                    <div className="flex min-w-0 items-center gap-2">
                      <span className="truncate text-sm font-medium text-foreground">
                        {row.label}
                      </span>
                      {row.billCount !== null && row.billCount > 0 && (
                        <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">
                          {row.billCount}{" "}
                          {row.billCount === 1 ? "order" : "orders"}
                        </span>
                      )}
                      {isSelected && (
                        <Badge
                          variant="secondary"
                          className="h-4 px-1.5 py-0 text-[10px] font-medium"
                        >
                          Filtered
                        </Badge>
                      )}
                    </div>
                    <div className="flex shrink-0 items-baseline gap-2 tabular-nums">
                      <span className="text-[11px] text-muted-foreground">
                        {row.sharePct.toFixed(0)}%
                      </span>
                      <span className="text-sm font-semibold text-foreground">
                        {formatINR(row.amount, { showDecimals: true })}
                      </span>
                    </div>
                  </div>
                  <div className="h-2.5 w-full overflow-hidden rounded-full bg-muted/70">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{
                        width: `${barWidthPct}%`,
                        backgroundColor: row.color,
                      }}
                    />
                  </div>
                </>
              );

              if (!isInteractive) {
                return (
                  <div
                    key={row.key}
                    className="space-y-1.5 rounded-lg px-2 py-1.5"
                  >
                    {inner}
                  </div>
                );
              }

              return (
                <button
                  key={row.key}
                  type="button"
                  onClick={() =>
                    onSelectFeeType(isSelected ? null : row.filterableFeeType)
                  }
                  className={cn(
                    "w-full space-y-1.5 rounded-lg px-2 py-1.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    isSelected
                      ? "bg-amber-50/80 ring-1 ring-amber-400/70 dark:bg-amber-950/30 dark:ring-amber-700"
                      : "hover:bg-muted/50"
                  )}
                >
                  {inner}
                </button>
              );
            })}

            {!useCombined && canCombine && (
              <div className="border-t border-border/60 pt-2.5 text-xs text-muted-foreground tabular-nums">
                Handling + platform combined:{" "}
                <span className="font-medium text-foreground">
                  {formatINR(
                    (handlingItem?.amount ?? 0) + (platformItem?.amount ?? 0),
                    { showDecimals: true }
                  )}
                </span>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
