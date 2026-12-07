"use client";

import Link from "next/link";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

interface KPICardProps {
  label: string;
  value: string | number;
  subtitle?: string;
  trend?: string;
  trendDirection?: "up" | "down" | "neutral";
  icon?: React.ReactNode;
  accentColor?: string;
  isLoading?: boolean;
  href?: string;
  onClick?: () => void;
  className?: string;
  valueClassName?: string;
}

export function KPICard({
  label,
  value,
  subtitle,
  trend,
  trendDirection = "neutral",
  icon,
  accentColor,
  isLoading = false,
  href,
  onClick,
  className,
  valueClassName,
}: KPICardProps) {
  const isInteractive = Boolean(href || onClick);

  const trendClasses =
    trendDirection === "up"
      ? "text-emerald-600 dark:text-emerald-400"
      : trendDirection === "down"
        ? "text-red-600 dark:text-red-400"
        : "text-muted-foreground";

  const TrendIcon =
    trendDirection === "up"
      ? ArrowUpRight
      : trendDirection === "down"
        ? ArrowDownRight
        : Minus;

  const cardBody = (
    <Card
      className={cn(
        "relative overflow-hidden transition-all",
        isInteractive &&
          "cursor-pointer hover:border-foreground/20 hover:shadow-xs",
        className
      )}
    >
      {accentColor && (
        <span
          className="absolute inset-y-0 left-0 w-1"
          style={{ backgroundColor: accentColor }}
          aria-hidden="true"
        />
      )}
      <CardHeader className="pb-2">
        <CardDescription className="flex items-center justify-between gap-2 text-[13px] font-normal text-muted-foreground">
          <span className="truncate">{label}</span>
          {icon && (
            <span className="shrink-0 text-muted-foreground">{icon}</span>
          )}
        </CardDescription>
        <CardTitle
          className={cn(
            "text-2xl font-bold tracking-tight tabular-nums sm:text-[28px]",
            valueClassName
          )}
        >
          {isLoading ? <Skeleton className="h-8 w-28" /> : value}
        </CardTitle>
      </CardHeader>
      {(trend || subtitle || isLoading) && (
        <CardContent className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {isLoading ? (
            <Skeleton className="h-4 w-36" />
          ) : (
            <>
              {trend && (
                <span
                  className={cn(
                    "inline-flex items-center gap-0.5 font-medium",
                    trendClasses
                  )}
                >
                  <TrendIcon className="h-3.5 w-3.5" />
                  <span>{trend}</span>
                </span>
              )}
              {subtitle && <span className="truncate">{subtitle}</span>}
            </>
          )}
        </CardContent>
      )}
    </Card>
  );

  if (href) {
    return (
      <Link href={href} className="block rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring">
        {cardBody}
      </Link>
    );
  }

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className="block w-full rounded-xl text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {cardBody}
      </button>
    );
  }

  return cardBody;
}
