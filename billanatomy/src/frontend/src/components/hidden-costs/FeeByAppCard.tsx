"use client";

import { Smartphone } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServiceMeta, VERTICAL_META } from "@/lib/constants";
import { cn, formatINR } from "@/lib/utils";
import type { ServiceFeeBreakdown, Vertical } from "@/types";

interface FeeByAppCardProps {
  services: ServiceFeeBreakdown[];
  selectedService: string | null;
  onSelectService: (service: string | null) => void;
  isLoading?: boolean;
  className?: string;
}

export function FeeByAppCard({
  services,
  selectedService,
  onSelectService,
  isLoading = false,
  className,
}: FeeByAppCardProps) {
  const maxFees = services.reduce((max, s) => Math.max(max, s.total_fees), 0);

  return (
    <Card id="hidden-costs-by-app" className={className}>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base font-semibold">
          <Smartphone className="h-4 w-4 text-muted-foreground" />
          <span>By app</span>
        </CardTitle>
        <CardDescription>
          Hidden fees charged per provider — click to filter orders
        </CardDescription>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="space-y-3">
            {Array.from({ length: 5 }).map((_, idx) => (
              <Skeleton key={idx} className="h-12 w-full rounded-lg" />
            ))}
          </div>
        ) : services.length === 0 ? (
          <div className="flex h-48 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <p className="text-sm font-medium text-foreground">
              No app fee data yet
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Sync receipts or upload invoice PDFs to compare hidden fees across
              Zomato, Blinkit, Uber, and District.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {services.map((entry) => {
              const serviceMeta = getServiceMeta(entry.service);
              const verticalMeta = VERTICAL_META[entry.vertical as Vertical];
              const label = serviceMeta?.label ?? entry.service;
              const dotColor =
                serviceMeta?.color ?? verticalMeta?.color ?? "#A3A3A3";
              const isSelected = selectedService === entry.service;
              const barPct =
                maxFees > 0 && entry.total_fees > 0
                  ? Math.max(4, (entry.total_fees / maxFees) * 100)
                  : 0;
              const feesExceedDiscounts = entry.net_impact < 0;

              return (
                <button
                  key={`${entry.service}-${entry.vertical}`}
                  type="button"
                  onClick={() =>
                    onSelectService(isSelected ? null : entry.service)
                  }
                  className={cn(
                    "w-full rounded-lg border px-3 py-2.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    isSelected
                      ? "border-amber-400/80 bg-amber-50/70 ring-1 ring-amber-400/50 dark:border-amber-700 dark:bg-amber-950/30"
                      : "border-border/70 bg-background hover:border-foreground/20 hover:bg-muted/40"
                  )}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex min-w-0 items-center gap-2.5">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full border border-black/10"
                        style={{ backgroundColor: dotColor }}
                        aria-hidden="true"
                      />
                      <span className="truncate text-sm font-medium text-foreground">
                        {label}
                      </span>
                      <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">
                        {entry.bill_count}{" "}
                        {entry.bill_count === 1 ? "order" : "orders"}
                      </span>
                      {isSelected && (
                        <Badge
                          variant="secondary"
                          className="h-4 px-1.5 py-0 text-[10px] font-medium"
                        >
                          Filtered
                        </Badge>
                      )}
                    </div>
                    <span className="shrink-0 text-sm font-bold tabular-nums text-foreground">
                      {formatINR(entry.total_fees, { showDecimals: true })}
                    </span>
                  </div>

                  {barPct > 0 && (
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-muted/70">
                      <div
                        className="h-full rounded-full bg-amber-700/85 transition-all duration-300 dark:bg-amber-500"
                        style={{ width: `${barPct}%` }}
                      />
                    </div>
                  )}

                  <div className="mt-1.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-0.5 text-[11px] text-muted-foreground tabular-nums">
                    <span>
                      {entry.fee_pct_of_spend.toFixed(1)}% of{" "}
                      {formatINR(entry.total_spend)} · avg{" "}
                      {formatINR(entry.avg_fee_per_order)}/order
                    </span>
                    <span
                      className={cn(
                        "font-medium",
                        entry.net_impact === 0
                          ? "text-muted-foreground"
                          : feesExceedDiscounts
                            ? "text-amber-800 dark:text-amber-400"
                            : "text-emerald-600 dark:text-emerald-400"
                      )}
                    >
                      Net {feesExceedDiscounts ? "−" : entry.net_impact > 0 ? "+" : ""}
                      {formatINR(Math.abs(entry.net_impact))}
                    </span>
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
