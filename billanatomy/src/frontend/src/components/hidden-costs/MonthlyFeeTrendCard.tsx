"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from "recharts";
import { TrendingUp } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn, formatINR, formatMonthLabel } from "@/lib/utils";
import type { FeeTrendPoint } from "@/types";

interface FeeTrendDatum {
  period: string;
  axisLabel: string;
  fullLabel: string;
  totalSpend: number;
  hiddenFees: number;
  discounts: number;
  netImpact: number;
  feePctOfSpend: number;
  billCount: number;
}

function FeeTrendTooltip({ active, payload }: TooltipContentProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const datum = payload[0]?.payload as FeeTrendDatum | undefined;
  if (!datum) {
    return null;
  }
  const feesHigher = datum.netImpact < 0;

  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="font-semibold text-foreground">{datum.fullLabel}</p>
      <div className="mt-1.5 space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Hidden fees</span>
          <span className="font-semibold text-[#92400E] dark:text-amber-400">
            {formatINR(datum.hiddenFees, { showDecimals: true })}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Discounts saved</span>
          <span className="font-medium text-emerald-600 dark:text-emerald-400">
            {formatINR(datum.discounts, { showDecimals: true })}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Net impact</span>
          <span
            className={cn(
              "font-semibold",
              feesHigher
                ? "text-[#92400E] dark:text-amber-400"
                : "text-emerald-600 dark:text-emerald-400"
            )}
          >
            {feesHigher ? "−" : datum.netImpact > 0 ? "+" : ""}
            {formatINR(Math.abs(datum.netImpact), { showDecimals: true })}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4 border-t border-border/60 pt-1 text-[11px] text-muted-foreground">
          <span>
            {datum.feePctOfSpend.toFixed(1)}% of {formatINR(datum.totalSpend)}
          </span>
          <span>
            {datum.billCount} {datum.billCount === 1 ? "order" : "orders"}
          </span>
        </div>
      </div>
    </div>
  );
}

interface MonthlyFeeTrendCardProps {
  points: FeeTrendPoint[];
  selectedMonth: string;
  onSelectMonth: (monthKey: string) => void;
  isLoading?: boolean;
  className?: string;
}

export function MonthlyFeeTrendCard({
  points,
  selectedMonth,
  onSelectMonth,
  isLoading = false,
  className,
}: MonthlyFeeTrendCardProps) {
  const chartData: FeeTrendDatum[] = points.map((pt) => ({
    period: pt.period,
    axisLabel: formatMonthLabel(pt.period, "short"),
    fullLabel: formatMonthLabel(pt.period, "long"),
    totalSpend: pt.total_spend,
    hiddenFees: pt.total_hidden_fees,
    discounts: pt.total_discounts,
    netImpact: pt.net_impact,
    feePctOfSpend: pt.fee_pct_of_spend,
    billCount: pt.bill_count,
  }));

  const momBadge = (() => {
    if (chartData.length < 2) {
      return null;
    }
    const targetIdx =
      selectedMonth !== "all"
        ? chartData.findIndex((pt) => pt.period === selectedMonth)
        : chartData.length - 1;
    if (targetIdx <= 0) {
      return null;
    }
    const current = chartData[targetIdx];
    const previous = chartData[targetIdx - 1];
    if (!current || !previous || previous.hiddenFees <= 0) {
      return null;
    }
    const pct = Math.round(
      ((current.hiddenFees - previous.hiddenFees) / previous.hiddenFees) * 100
    );
    const prevShort = formatMonthLabel(previous.period, "short").split(" ")[0];
    return {
      pct,
      label: `${pct > 0 ? "+" : ""}${pct}% vs ${prevShort}`,
    };
  })();

  const handleBarClick = (entry: unknown) => {
    const payload = (entry as { payload?: FeeTrendDatum } | null)?.payload;
    if (!payload?.period) {
      return;
    }
    onSelectMonth(selectedMonth === payload.period ? "all" : payload.period);
  };

  return (
    <Card id="monthly-fee-trends" className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <TrendingUp className="h-4 w-4 text-muted-foreground" />
              <span>Monthly fee trends</span>
              {momBadge && (
                <Badge
                  variant="outline"
                  className={cn(
                    "h-5 px-1.5 py-0 text-[10px] font-medium tabular-nums",
                    momBadge.pct > 0
                      ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300"
                      : momBadge.pct < 0
                        ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
                        : "text-muted-foreground"
                  )}
                >
                  {momBadge.label}
                </Badge>
              )}
            </CardTitle>
            <CardDescription>
              Fees vs discounts per month — click a bar to focus or clear month
            </CardDescription>
          </div>

          <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-xs"
                style={{ backgroundColor: "#92400E" }}
              />
              <span>Fees</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-xs"
                style={{ backgroundColor: "#059669" }}
              />
              <span>Discounts</span>
            </span>
          </div>
        </div>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <Skeleton className="h-56 w-full rounded-lg" />
        ) : chartData.length === 0 ? (
          <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center text-xs text-muted-foreground">
            No monthly fee trend data available yet.
          </div>
        ) : (
          <div className="h-56 w-full">
            <ResponsiveContainer
              width="100%"
              height="100%"
              initialDimension={{ width: 480, height: 224 }}
            >
              <BarChart
                data={chartData}
                margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
                barGap={4}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  vertical={false}
                  stroke="var(--border)"
                />
                <XAxis
                  dataKey="axisLabel"
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                />
                <YAxis
                  tickLine={false}
                  axisLine={false}
                  tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                  tickFormatter={(val: number) => {
                    if (val === 0) {
                      return "₹0";
                    }
                    if (val >= 1000) {
                      const k = val / 1000;
                      return `₹${Number.isInteger(k) ? k : k.toFixed(1)}k`;
                    }
                    return `₹${Math.round(val)}`;
                  }}
                />
                <Tooltip
                  cursor={{ fill: "var(--muted)", opacity: 0.4 }}
                  content={FeeTrendTooltip}
                />
                <Bar
                  dataKey="hiddenFees"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={28}
                  className="cursor-pointer"
                  onClick={handleBarClick}
                >
                  {chartData.map((datum) => (
                    <Cell
                      key={`fees-${datum.period}`}
                      fill="#92400E"
                      fillOpacity={
                        selectedMonth === "all" || selectedMonth === datum.period
                          ? 1
                          : 0.35
                      }
                    />
                  ))}
                </Bar>
                <Bar
                  dataKey="discounts"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={28}
                  className="cursor-pointer"
                  onClick={handleBarClick}
                >
                  {chartData.map((datum) => (
                    <Cell
                      key={`disc-${datum.period}`}
                      fill="#059669"
                      fillOpacity={
                        selectedMonth === "all" || selectedMonth === datum.period
                          ? 1
                          : 0.35
                      }
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
