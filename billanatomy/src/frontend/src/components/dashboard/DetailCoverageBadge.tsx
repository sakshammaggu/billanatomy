"use client";

import { AlertCircle, CheckCircle2 } from "lucide-react";

import { Skeleton } from "@/components/ui/skeleton";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { DetailCoverageSummary } from "@/types";

interface DetailCoverageBadgeProps {
  coverage?: DetailCoverageSummary;
  isLoading?: boolean;
  active?: boolean;
  onClick?: () => void;
  className?: string;
}

export function DetailCoverageBadge({
  coverage,
  isLoading = false,
  active = false,
  onClick,
  className,
}: DetailCoverageBadgeProps) {
  if (isLoading) {
    return <Skeleton className="h-8 w-40 rounded-full" />;
  }

  const totalCount = coverage?.total_count ?? 0;
  const fullCount = coverage?.full_count ?? 0;
  const totalsOnlyCount = coverage?.totals_only_count ?? 0;
  const needsCheckCount = coverage?.needs_check_count ?? 0;
  const attentionCount = totalsOnlyCount + needsCheckCount;
  const pct = Math.round(coverage?.full_coverage_pct ?? 0);

  const toneClasses =
    totalCount === 0
      ? "border-border bg-muted/60 text-muted-foreground"
      : pct >= 70
        ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
        : pct >= 40
          ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
          : "border-red-200 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300";

  const labelText =
    totalCount === 0 ? "Detail coverage —" : `Detail coverage ${pct}%`;

  const tooltipText =
    totalCount === 0
      ? "No bills captured in this timeframe yet."
      : attentionCount > 0
        ? `${fullCount} full · ${totalsOnlyCount} totals only · ${needsCheckCount} needs check. ${
            active
              ? "Click to show all orders."
              : `Click to view ${attentionCount} order${
                  attentionCount === 1 ? "" : "s"
                } needing attention.`
          }`
        : `All ${fullCount} orders have reconciled full breakdowns.`;

  const pill = (
    <button
      type="button"
      onClick={onClick}
      disabled={!onClick || totalCount === 0}
      aria-pressed={active}
      className={cn(
        "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-xs font-medium transition-all",
        toneClasses,
        onClick &&
          totalCount > 0 &&
          "cursor-pointer hover:brightness-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        active && "ring-2 ring-primary ring-offset-1 ring-offset-background",
        (!onClick || totalCount === 0) && "cursor-default",
        className
      )}
    >
      {attentionCount > 0 ? (
        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
      ) : (
        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
      )}
      <span className="tabular-nums">{labelText}</span>
      {attentionCount > 0 && (
        <span className="rounded-full bg-black/8 px-1.5 py-0.5 text-[10px] leading-none font-semibold dark:bg-white/12">
          {attentionCount} to check
        </span>
      )}
    </button>
  );

  return (
    <Tooltip>
      <TooltipTrigger asChild>{pill}</TooltipTrigger>
      <TooltipContent side="bottom">{tooltipText}</TooltipContent>
    </Tooltip>
  );
}
