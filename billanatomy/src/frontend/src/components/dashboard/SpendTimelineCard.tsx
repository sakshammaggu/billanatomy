"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  type TooltipContentProps,
  XAxis,
  YAxis,
} from "recharts";
import { TrendingUp } from "lucide-react";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatBillDate, formatINR, formatMonthLabel } from "@/lib/utils";
import type { TimelineBucket } from "@/types";

interface TimelineChartDatum {
  period: string;
  axisLabel: string;
  fullLabel: string;
  baseSpend: number;
  totalSpend: number;
  hiddenFees: number;
  discounts: number;
  billCount: number;
}

function formatAxisPeriod(period: string, granularity: "day" | "month"): string {
  if (granularity === "month") {
    return formatMonthLabel(period, "short");
  }
  return formatBillDate(`${period}T00:00:00`, "d MMM");
}

function formatFullPeriod(period: string, granularity: "day" | "month"): string {
  if (granularity === "month") {
    return formatMonthLabel(period, "long");
  }
  return formatBillDate(`${period}T00:00:00`, "EEE, MMM d, yyyy");
}

function TimelineChartTooltip({
  active,
  payload,
}: TooltipContentProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const datum = payload[0]?.payload as TimelineChartDatum | undefined;
  if (!datum) {
    return null;
  }

  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="font-semibold text-foreground">{datum.fullLabel}</p>
      <div className="mt-1.5 space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Total spend</span>
          <span className="font-semibold text-foreground">
            {formatINR(datum.totalSpend, { showDecimals: true })}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-muted-foreground">Fees &amp; extras</span>
          <span className="font-medium text-amber-700 dark:text-amber-400">
            {formatINR(datum.hiddenFees, { showDecimals: true })}
          </span>
        </div>
        {datum.discounts > 0 && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-muted-foreground">Discounts</span>
            <span className="font-medium text-emerald-600 dark:text-emerald-400">
              -{formatINR(datum.discounts, { showDecimals: true })}
            </span>
          </div>
        )}
        <div className="flex items-center justify-between gap-4 border-t border-border/60 pt-1 text-[11px] text-muted-foreground">
          <span>Orders</span>
          <span>{datum.billCount}</span>
        </div>
      </div>
    </div>
  );
}

interface SpendTimelineCardProps {
  points?: TimelineBucket[];
  granularity: "day" | "month";
  isLoading?: boolean;
  onSelectMonth?: (monthKey: string) => void;
  title?: string;
  description?: string;
  primaryColor?: string;
  feesColor?: string;
  primaryLabel?: string;
  emptyMessage?: string;
  className?: string;
}

export function SpendTimelineCard({
  points = [],
  granularity,
  isLoading = false,
  onSelectMonth,
  title,
  description,
  primaryColor = "#2563EB",
  feesColor = "#B45309",
  primaryLabel = "Order spend",
  emptyMessage,
  className,
}: SpendTimelineCardProps) {
  const chartData: TimelineChartDatum[] = points.map((pt) => ({
    period: pt.period,
    axisLabel: formatAxisPeriod(pt.period, granularity),
    fullLabel: formatFullPeriod(pt.period, granularity),
    baseSpend: Math.max(0, Number((pt.total_spend - pt.total_hidden_fees).toFixed(2))),
    totalSpend: pt.total_spend,
    hiddenFees: pt.total_hidden_fees,
    discounts: pt.total_discounts,
    billCount: pt.bill_count,
  }));

  const isMonthlyClickable = granularity === "month" && Boolean(onSelectMonth);
  const resolvedTitle =
    title ?? (granularity === "month" ? "Monthly spend trend" : "Daily spend");
  const resolvedDescription =
    description ??
    (granularity === "month"
      ? "Spend vs hidden fees across months — click a bar to inspect that month"
      : "Daily spend and hidden fees across the selected month");

  return (
    <Card className={className}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              <TrendingUp className="h-4 w-4 text-muted-foreground" />
              <span>{resolvedTitle}</span>
            </CardTitle>
            <CardDescription>{resolvedDescription}</CardDescription>
          </div>
          <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-xs"
                style={{ backgroundColor: primaryColor }}
              />
              <span>{primaryLabel}</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span
                className="h-2.5 w-2.5 rounded-xs"
                style={{ backgroundColor: feesColor }}
              />
              <span>Fees</span>
            </span>
          </div>
        </div>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <Skeleton className="h-52 w-full rounded-lg" />
        ) : chartData.length === 0 ? (
          <div className="flex h-52 items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center text-xs text-muted-foreground">
            {emptyMessage ??
              "No timeline spending data available for this timeframe yet."}
          </div>
        ) : (
          <div className="h-52 w-full">
            <ResponsiveContainer
              width="100%"
              height="100%"
              initialDimension={{ width: 480, height: 208 }}
            >
              <BarChart
                data={chartData}
                margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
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
                  tickFormatter={(val: number) =>
                    val >= 1000 ? `₹${Math.round(val / 1000)}k` : `₹${val}`
                  }
                />
                <Tooltip
                  cursor={{ fill: "var(--muted)", opacity: 0.45 }}
                  content={TimelineChartTooltip}
                />
                <Bar
                  dataKey="baseSpend"
                  stackId="spend"
                  fill={primaryColor}
                  maxBarSize={44}
                  radius={[0, 0, 4, 4]}
                  className={isMonthlyClickable ? "cursor-pointer" : undefined}
                  onClick={(entry) => {
                    if (
                      isMonthlyClickable &&
                      entry?.payload &&
                      typeof (entry.payload as TimelineChartDatum).period === "string"
                    ) {
                      onSelectMonth?.((entry.payload as TimelineChartDatum).period);
                    }
                  }}
                />
                <Bar
                  dataKey="hiddenFees"
                  stackId="spend"
                  fill={feesColor}
                  maxBarSize={44}
                  radius={[4, 4, 0, 0]}
                  className={isMonthlyClickable ? "cursor-pointer" : undefined}
                  onClick={(entry) => {
                    if (
                      isMonthlyClickable &&
                      entry?.payload &&
                      typeof (entry.payload as TimelineChartDatum).period === "string"
                    ) {
                      onSelectMonth?.((entry.payload as TimelineChartDatum).period);
                    }
                  }}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
