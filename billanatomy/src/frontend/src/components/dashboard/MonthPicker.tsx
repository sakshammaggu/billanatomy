"use client";

import { useSyncExternalStore } from "react";
import { Calendar, Check, ChevronDown, ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import {
  cn,
  formatINR,
  formatMonthLabel,
  getCurrentMonthKey,
  shiftMonthKey,
} from "@/lib/utils";

export interface MonthOptionSummary {
  period: string;
  bill_count: number;
  total_spend: number;
}

interface MonthPickerProps {
  selectedMonth: string;
  onSelectMonth: (month: string) => void;
  availableMonths?: MonthOptionSummary[];
  disabled?: boolean;
  className?: string;
}

const NOOP_SUBSCRIBE = () => () => {};
const getServerMonthKey = () => "";

export function MonthPicker({
  selectedMonth,
  onSelectMonth,
  availableMonths = [],
  disabled = false,
  className,
}: MonthPickerProps) {
  const currentCalendarMonth = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getCurrentMonthKey,
    getServerMonthKey
  );
  const recentCalendarMonths = currentCalendarMonth
    ? Array.from({ length: 6 }, (_, idx) =>
        shiftMonthKey(currentCalendarMonth, -idx)
      )
    : [];

  const dataByPeriod = new Map<string, MonthOptionSummary>();
  for (const item of availableMonths) {
    dataByPeriod.set(item.period, item);
  }

  const orderedMonthKeys = Array.from(
    new Set<string>([
      ...availableMonths.map((m) => m.period),
      ...recentCalendarMonths,
      ...(selectedMonth !== "all" ? [selectedMonth] : []),
    ])
  ).sort((a, b) => b.localeCompare(a));

  const latestActiveOrCurrentMonth =
    orderedMonthKeys[0] ?? (availableMonths[0]?.period ?? "");
  const isAllTime = selectedMonth === "all";
  const currentMonthLimit = recentCalendarMonths[0] ?? latestActiveOrCurrentMonth;
  const canStepNext =
    !isAllTime &&
    Boolean(currentMonthLimit) &&
    selectedMonth < currentMonthLimit;

  const handleStepPrev = () => {
    if (isAllTime) {
      if (latestActiveOrCurrentMonth) {
        onSelectMonth(latestActiveOrCurrentMonth);
      }
      return;
    }
    onSelectMonth(shiftMonthKey(selectedMonth, -1));
  };

  const handleStepNext = () => {
    if (isAllTime) {
      return;
    }
    const nextMonth = shiftMonthKey(selectedMonth, 1);
    if (currentMonthLimit && nextMonth > currentMonthLimit) {
      onSelectMonth("all");
      return;
    }
    onSelectMonth(nextMonth);
  };

  const displayLabel = isAllTime
    ? "All time"
    : formatMonthLabel(selectedMonth, "short");

  return (
    <div
      className={cn(
        "inline-flex items-center rounded-lg border border-border bg-card shadow-2xs",
        className
      )}
    >
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        onClick={handleStepPrev}
        disabled={disabled || (isAllTime && !latestActiveOrCurrentMonth)}
        aria-label="Previous month"
        className="h-8 w-8 rounded-r-none border-r border-border"
      >
        <ChevronLeft className="h-3.5 w-3.5" />
      </Button>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={disabled}
            aria-label="Select month"
            className="h-8 gap-1.5 rounded-none px-3 text-xs font-medium"
          >
            <Calendar className="h-3.5 w-3.5 text-muted-foreground" />
            <span>{displayLabel}</span>
            <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-64">
          <DropdownMenuLabel>Timeframe</DropdownMenuLabel>
          <DropdownMenuItem
            onSelect={() => onSelectMonth("all")}
            className="flex items-center justify-between gap-2"
          >
            <span className="font-medium">All time</span>
            {isAllTime && <Check className="h-3.5 w-3.5 text-primary" />}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuLabel>By month</DropdownMenuLabel>
          {orderedMonthKeys.length === 0 ? (
            <DropdownMenuItem disabled>No months available</DropdownMenuItem>
          ) : (
            orderedMonthKeys.map((monthKey) => {
              const summary = dataByPeriod.get(monthKey);
              const isSelected = selectedMonth === monthKey;
              return (
                <DropdownMenuItem
                  key={monthKey}
                  onSelect={() => onSelectMonth(monthKey)}
                  className="flex items-center justify-between gap-2"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-xs font-medium">
                      {formatMonthLabel(monthKey, "long")}
                    </p>
                    <p className="text-[11px] text-muted-foreground tabular-nums">
                      {summary
                        ? `${summary.bill_count} ${
                            summary.bill_count === 1 ? "order" : "orders"
                          } · ${formatINR(summary.total_spend)}`
                        : "No orders recorded"}
                    </p>
                  </div>
                  {isSelected && (
                    <Check className="h-3.5 w-3.5 shrink-0 text-primary" />
                  )}
                </DropdownMenuItem>
              );
            })
          )}
        </DropdownMenuContent>
      </DropdownMenu>

      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        onClick={handleStepNext}
        disabled={disabled || !canStepNext}
        aria-label="Next month"
        className="h-8 w-8 rounded-l-none border-l border-border"
      >
        <ChevronRight className="h-3.5 w-3.5" />
      </Button>
    </div>
  );
}
