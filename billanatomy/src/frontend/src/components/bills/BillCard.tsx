"use client";

import {
  ArrowRight,
  Car,
  ChevronRight,
  FileText,
  Mail,
  PenLine,
  Receipt,
  Star,
  Ticket,
  Utensils,
  Zap,
} from "lucide-react";

import { DetailLevelBadge } from "@/components/bills/DetailLevelBadge";
import { StarRating } from "@/components/bills/StarRating";
import { Badge } from "@/components/ui/badge";
import { getServiceMeta, VERTICAL_META } from "@/lib/constants";
import {
  cn,
  extractEventMetadata,
  extractRideMetadata,
  formatBillDisplayDate,
  formatDurationMinutes,
  formatEventTypeLabel,
  formatINR,
} from "@/lib/utils";
import type { Bill, BillSummary, Vertical } from "@/types";

type BillCardData = BillSummary | Bill;

interface BillCardProps {
  bill: BillCardData;
  onSelect?: (bill: BillCardData) => void;
  selected?: boolean;
  className?: string;
}

function renderVerticalIcon(vertical: string) {
  switch (vertical) {
    case "food":
      return <Utensils className="h-4 w-4" />;
    case "rides":
      return <Car className="h-4 w-4" />;
    case "quick_commerce":
      return <Zap className="h-4 w-4" />;
    case "events":
      return <Ticket className="h-4 w-4" />;
    default:
      return <Receipt className="h-4 w-4" />;
  }
}

function getItemsCount(bill: BillCardData): number {
  if ("items_count" in bill && typeof bill.items_count === "number") {
    return bill.items_count;
  }
  if ("items" in bill && Array.isArray(bill.items)) {
    return bill.items.length;
  }
  return 0;
}

function getHiddenFeesTotal(bill: BillCardData): number {
  if ("hidden_fees_total" in bill && typeof bill.hidden_fees_total === "number") {
    return bill.hidden_fees_total;
  }
  if ("charges" in bill && bill.charges) {
    const c = bill.charges;
    return (
      c.delivery_fee +
      c.platform_fee +
      c.handling_fee +
      c.small_cart_fee +
      c.packaging_fee +
      c.surge_fee +
      c.convenience_fee +
      c.shipping_fee +
      c.other_charges
    );
  }
  return 0;
}

function renderSourceIcon(sourceType: string) {
  switch (sourceType) {
    case "pdf":
      return <FileText className="h-3 w-3" />;
    case "manual":
      return <PenLine className="h-3 w-3" />;
    default:
      return <Mail className="h-3 w-3" />;
  }
}

export function BillCard({
  bill,
  onSelect,
  selected = false,
  className,
}: BillCardProps) {
  const serviceMeta = getServiceMeta(bill.source_service);
  const verticalMeta = VERTICAL_META[bill.vertical as Vertical];

  const displayName = bill.canonical_merchant || bill.merchant_name;
  const serviceLabel = serviceMeta?.label ?? bill.source_service;
  const serviceColor = serviceMeta?.color ?? verticalMeta?.color ?? "#A3A3A3";
  const itemsCount = getItemsCount(bill);
  const hiddenFees = getHiddenFeesTotal(bill);
  const smallCartFee =
    "small_cart_fee" in bill && typeof bill.small_cart_fee === "number"
      ? bill.small_cart_fee
      : "charges" in bill && bill.charges
        ? bill.charges.small_cart_fee
        : 0;
  const itemsPreview =
    "items_preview" in bill && Array.isArray(bill.items_preview)
      ? bill.items_preview
      : "items" in bill && Array.isArray(bill.items)
        ? bill.items.slice(0, 3).map((item) => item.name).filter(Boolean)
        : [];
  const isTotalsOnly = bill.detail_level === "totals_only";
  const isNeedsCheck = bill.detail_level === "parsed_needs_check";
  const rideMeta =
    bill.vertical === "rides" ? extractRideMetadata(bill.metadata) : null;
  const eventMeta =
    bill.vertical === "events" ? extractEventMetadata(bill.metadata) : null;
  const eventLineParts = eventMeta
    ? [
        eventMeta.venue,
        eventMeta.screen,
        eventMeta.seats ? `Seats: ${eventMeta.seats}` : null,
        eventMeta.eventDate,
      ].filter((part): part is string => Boolean(part))
    : [];
  const rideDuration = rideMeta
    ? formatDurationMinutes(rideMeta.durationMinutes)
    : "";
  const rideTimeSpan =
    rideMeta?.pickupTime && rideMeta?.dropTime
      ? `${rideMeta.pickupTime} – ${rideMeta.dropTime}`
      : rideMeta?.pickupTime || null;

  const content = (
    <div className="flex min-w-0 items-center justify-between gap-3">
      <div className="flex min-w-0 flex-1 items-start gap-3 sm:items-center">
        <div
          className={cn(
            "relative flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border",
            isTotalsOnly
              ? "border-amber-200 bg-amber-50/80 text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300"
              : isNeedsCheck
                ? "border-red-200 bg-red-50/80 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
                : "border-border bg-muted/40 text-foreground"
          )}
          aria-hidden="true"
        >
          {renderVerticalIcon(bill.vertical)}
          <span
            className="absolute -right-0.5 -bottom-0.5 h-2.5 w-2.5 rounded-full border border-card"
            style={{ backgroundColor: serviceColor }}
          />
        </div>

        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
              <span
                className="h-2 w-2 rounded-full"
                style={{ backgroundColor: serviceColor }}
                aria-hidden="true"
              />
              <span>{serviceLabel}</span>
            </span>
            <span className="text-muted-foreground/50">·</span>
            <p className="truncate text-sm font-semibold text-foreground">
              {displayName}
            </p>
            {bill.order_ref && (
              <span className="hidden font-mono text-[11px] text-muted-foreground sm:inline">
                #{bill.order_ref}
              </span>
            )}
            {eventMeta?.eventType && (
              <Badge
                variant="outline"
                className="h-4 border-purple-200 bg-purple-50 px-1.5 py-0 text-[10px] font-medium text-purple-800 dark:border-purple-900 dark:bg-purple-950/50 dark:text-purple-300"
              >
                {formatEventTypeLabel(eventMeta.eventType)}
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-muted-foreground">
            <span>
              {formatBillDisplayDate(bill.order_date, {
                hasTime: bill.order_date_has_time !== false,
                variant: "short",
              })}
            </span>
            {rideMeta?.distanceKm && (
              <>
                <span aria-hidden="true">·</span>
                <span className="tabular-nums">
                  {rideMeta.distanceKm.toFixed(1)} km
                </span>
              </>
            )}
            {rideDuration && (
              <>
                <span aria-hidden="true">·</span>
                <span className="tabular-nums">{rideDuration}</span>
              </>
            )}
            {rideTimeSpan && (
              <>
                <span aria-hidden="true">·</span>
                <span className="tabular-nums">{rideTimeSpan}</span>
              </>
            )}
            {rideMeta?.licensePlate && (
              <>
                <span aria-hidden="true">·</span>
                <span className="font-mono text-[11px] font-medium text-foreground/80">
                  {rideMeta.licensePlate}
                </span>
              </>
            )}
            {rideMeta?.driverName && (
              <>
                <span aria-hidden="true">·</span>
                <span className="inline-flex items-center gap-1">
                  <span>{rideMeta.driverName}</span>
                  {rideMeta.driverRating !== null && (
                    <span className="inline-flex items-center gap-0.5 text-[11px] text-amber-700 dark:text-amber-400">
                      <Star className="h-2.5 w-2.5 fill-amber-400 text-amber-500" />
                      {rideMeta.driverRating.toFixed(2)}
                    </span>
                  )}
                </span>
              </>
            )}
            {itemsCount > 0 && !rideMeta && !eventMeta && (
              <>
                <span aria-hidden="true">·</span>
                <span>
                  {itemsCount} {itemsCount === 1 ? "item" : "items"}
                </span>
              </>
            )}
            {eventMeta?.ticketCount && eventMeta.ticketCount > 0 && (
              <>
                <span aria-hidden="true">·</span>
                <span>
                  {eventMeta.ticketCount}{" "}
                  {eventMeta.ticketCount === 1 ? "ticket" : "tickets"}
                </span>
              </>
            )}
            {isTotalsOnly && itemsCount === 0 && !rideMeta && (
              <>
                <span aria-hidden="true">·</span>
                <span className="font-medium text-amber-800 dark:text-amber-300">
                  Summary total only
                </span>
              </>
            )}
            {smallCartFee > 0 && (
              <>
                <span aria-hidden="true">·</span>
                <Badge
                  variant="outline"
                  className="h-4 border-amber-200 bg-amber-50 px-1.5 py-0 text-[10px] font-medium text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
                >
                  Small-cart {formatINR(smallCartFee)}
                </Badge>
              </>
            )}
            {hiddenFees > 0 && (
              <>
                <span aria-hidden="true">·</span>
                <span className="text-amber-700 dark:text-amber-400">
                  {formatINR(hiddenFees, { showDecimals: true })} fees
                </span>
              </>
            )}
            <span className="inline-flex items-center gap-1 capitalize">
              {renderSourceIcon(bill.source_type)}
              <span>{bill.source_type}</span>
            </span>
            {bill.user_rating ? (
              <StarRating value={bill.user_rating} readonly size="sm" />
            ) : null}
            {bill.user_tags.slice(0, 2).map((tag) => (
              <Badge
                key={tag}
                variant="secondary"
                className="h-4 px-1.5 py-0 text-[10px] font-normal"
              >
                {tag}
              </Badge>
            ))}
          </div>

          {rideMeta && (rideMeta.pickup || rideMeta.drop) && (
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <span className="max-w-[45%] truncate">{rideMeta.pickup ?? "Pickup"}</span>
              <ArrowRight className="h-3 w-3 shrink-0 text-muted-foreground/70" />
              <span className="max-w-[45%] truncate">{rideMeta.drop ?? "Drop"}</span>
            </div>
          )}

          {eventLineParts.length > 0 && (
            <p className="truncate text-[11px] text-muted-foreground">
              {eventLineParts.join(" · ")}
            </p>
          )}

          {!rideMeta && !eventMeta && isTotalsOnly && (
            <p className="truncate text-[11px] text-amber-800/90 dark:text-amber-300/90">
              No itemized basket or fee split · Upload PDF invoice or re-sync for full breakdown
            </p>
          )}

          {!rideMeta && isNeedsCheck && (
            <p className="truncate text-[11px] text-red-700/90 dark:text-red-300/90">
              Parsed items &amp; charges differ from total paid · Open drawer to verify
            </p>
          )}

          {!rideMeta &&
            !eventMeta &&
            !isTotalsOnly &&
            !isNeedsCheck &&
            itemsPreview.length > 0 && (
              <p className="truncate text-[11px] text-muted-foreground">
                {itemsPreview.join(", ")}
                {itemsCount > itemsPreview.length
                  ? ` +${itemsCount - itemsPreview.length} more`
                  : ""}
              </p>
            )}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2.5">
        <div className="flex flex-col items-end gap-1">
          <span className="text-sm font-bold tracking-tight tabular-nums text-foreground sm:text-base">
            {formatINR(bill.total_paid, { showDecimals: true })}
          </span>
          <DetailLevelBadge level={bill.detail_level} />
        </div>
        {onSelect && (
          <ChevronRight className="h-4 w-4 text-muted-foreground/60 transition-transform group-hover:translate-x-0.5" />
        )}
      </div>
    </div>
  );

  const cardClasses = cn(
    "group w-full rounded-xl border p-3.5 text-left transition-all sm:p-4",
    selected
      ? "border-primary/60 bg-accent/30 ring-1 ring-primary/30"
      : isTotalsOnly
        ? "border-dashed border-amber-300/90 bg-amber-50/25 dark:border-amber-800/70 dark:bg-amber-950/15"
        : isNeedsCheck
          ? "border-red-200/90 bg-red-50/20 dark:border-red-900/70 dark:bg-red-950/15"
          : "border-border bg-card",
    onSelect &&
      "cursor-pointer hover:border-foreground/20 hover:shadow-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
    className
  );

  if (onSelect) {
    return (
      <button
        type="button"
        onClick={() => onSelect(bill)}
        className={cardClasses}
      >
        {content}
      </button>
    );
  }

  return <div className={cardClasses}>{content}</div>;
}
