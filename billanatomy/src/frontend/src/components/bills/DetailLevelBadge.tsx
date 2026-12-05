import { Badge } from "@/components/ui/badge";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { DETAIL_LEVEL_META } from "@/lib/constants";
import { cn } from "@/lib/utils";
import type { DetailLevel } from "@/types";

const DETAIL_DESCRIPTIONS: Record<DetailLevel, string> = {
  full: "Line items, fees, discounts, and total reconciled within ₹1.",
  totals_only: "Only total amount captured; itemized bill breakdown is missing.",
  parsed_needs_check:
    "Parsed items and charges differ from total paid; review recommended.",
};

interface DetailLevelBadgeProps {
  level: DetailLevel;
  showTooltip?: boolean;
  className?: string;
}

export function DetailLevelBadge({
  level,
  showTooltip = true,
  className,
}: DetailLevelBadgeProps) {
  const meta = DETAIL_LEVEL_META[level];
  const badge = (
    <Badge
      variant="outline"
      className={cn("h-5 px-2 text-[11px] font-medium", meta.className, className)}
    >
      {meta.label}
    </Badge>
  );

  if (!showTooltip) {
    return badge;
  }

  return (
    <Tooltip>
      <TooltipTrigger asChild>{badge}</TooltipTrigger>
      <TooltipContent side="top">{DETAIL_DESCRIPTIONS[level]}</TooltipContent>
    </Tooltip>
  );
}
