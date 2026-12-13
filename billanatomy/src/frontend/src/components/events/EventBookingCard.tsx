"use client";

import {
  Calendar,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  FileText,
  MapPin,
  Monitor,
  PanelRightOpen,
  Ticket,
  Utensils,
} from "lucide-react";

import { DetailLevelBadge } from "@/components/bills/DetailLevelBadge";
import { StarRating } from "@/components/bills/StarRating";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { useBillDetail } from "@/hooks";
import { getBillPdfUrl } from "@/lib/api";
import { getServiceMeta } from "@/lib/constants";
import {
  cn,
  computeTotalCharges,
  extractEventMetadata,
  formatBillDisplayDate,
  formatEventTypeLabel,
  formatINR,
} from "@/lib/utils";
import type { BillSummary } from "@/types";

interface EventBookingCardProps {
  bill: BillSummary;
  expanded: boolean;
  selected?: boolean;
  onToggleExpand: (billId: string) => void;
  onOpenDrawer: (billId: string) => void;
}

export function EventBookingCard({
  bill,
  expanded,
  selected = false,
  onToggleExpand,
  onOpenDrawer,
}: EventBookingCardProps) {
  const { data: detail, isLoading: isDetailLoading } = useBillDetail(
    expanded ? bill.id : null
  );

  const serviceMeta = getServiceMeta(bill.source_service);
  const serviceColor = serviceMeta?.color ?? "#7C3AED";
  const eventMeta = extractEventMetadata(
    detail?.metadata ?? bill.metadata
  );
  const eventTypeLabel = formatEventTypeLabel(eventMeta.eventType);
  const displayName =
    eventMeta.eventName || bill.canonical_merchant || bill.merchant_name;

  const convFee =
    detail?.charges.convenience_fee ?? bill.convenience_fee ?? 0;
  const taxes = detail?.charges.taxes ?? bill.taxes ?? 0;
  const convPct =
    bill.total_paid > 0 && convFee > 0
      ? ((convFee / bill.total_paid) * 100).toFixed(1)
      : null;

  return (
    <div
      className={cn(
        "rounded-xl border bg-card transition-all",
        selected || expanded
          ? "border-primary/50 ring-1 ring-primary/25"
          : "border-border hover:border-foreground/20"
      )}
    >
      {/* Expandable Header Trigger */}
      <button
        type="button"
        onClick={() => onToggleExpand(bill.id)}
        aria-expanded={expanded}
        className="flex w-full items-start justify-between gap-3 rounded-xl p-4 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <div
            className="relative mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-purple-200/80 bg-purple-50/70 text-purple-700 dark:border-purple-900 dark:bg-purple-950/40 dark:text-purple-300"
            aria-hidden="true"
          >
            <Ticket className="h-4 w-4" />
            <span
              className="absolute -right-0.5 -bottom-0.5 h-2.5 w-2.5 rounded-full border border-card"
              style={{ backgroundColor: serviceColor }}
            />
          </div>

          <div className="min-w-0 flex-1 space-y-1.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ backgroundColor: serviceColor }}
                  aria-hidden="true"
                />
                <span>{serviceMeta?.label ?? bill.source_service}</span>
              </span>
              <span className="text-muted-foreground/50">·</span>
              <p className="truncate text-sm font-semibold text-foreground">
                {displayName}
              </p>
              <Badge
                variant="outline"
                className="h-4 border-purple-200 bg-purple-50 px-1.5 py-0 text-[10px] font-medium text-purple-800 dark:border-purple-900 dark:bg-purple-950/50 dark:text-purple-300"
              >
                {eventTypeLabel}
              </Badge>
              {bill.order_ref && (
                <span className="hidden font-mono text-[11px] text-muted-foreground sm:inline">
                  #{bill.order_ref}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-muted-foreground">
              <span>
                {formatBillDisplayDate(bill.order_date, {
                  hasTime: bill.order_date_has_time !== false,
                  variant: "short",
                })}
              </span>
              {eventMeta.ticketCount && eventMeta.ticketCount > 0 && (
                <>
                  <span aria-hidden="true">·</span>
                  <span>
                    {eventMeta.ticketCount}{" "}
                    {eventMeta.ticketCount === 1 ? "ticket" : "tickets"}
                  </span>
                </>
              )}
              {convFee > 0 && (
                <>
                  <span aria-hidden="true">·</span>
                  <span className="font-medium text-amber-700 dark:text-amber-400">
                    {formatINR(convFee, { showDecimals: true })} conv. fee
                    {convPct ? ` (${convPct}%)` : ""}
                  </span>
                </>
              )}
              {bill.user_rating ? (
                <StarRating value={bill.user_rating} readonly size="sm" />
              ) : null}
            </div>

            {(eventMeta.venue ||
              eventMeta.screen ||
              eventMeta.seats ||
              eventMeta.eventDate) && (
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
                {eventMeta.venue && (
                  <span className="inline-flex items-center gap-1">
                    <MapPin className="h-3 w-3 shrink-0" />
                    <span className="truncate">{eventMeta.venue}</span>
                  </span>
                )}
                {eventMeta.screen && (
                  <span className="inline-flex items-center gap-1">
                    <Monitor className="h-3 w-3 shrink-0" />
                    <span>{eventMeta.screen}</span>
                  </span>
                )}
                {eventMeta.seats && (
                  <span className="font-medium text-foreground/80">
                    Seats: {eventMeta.seats}
                  </span>
                )}
                {eventMeta.eventDate && (
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="h-3 w-3 shrink-0" />
                    <span>{eventMeta.eventDate}</span>
                  </span>
                )}
              </div>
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
          <span className="mt-1 flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground">
            {expanded ? (
              <ChevronUp className="h-4 w-4" />
            ) : (
              <ChevronDown className="h-4 w-4" />
            )}
          </span>
        </div>
      </button>

      {/* Expanded Booking Breakdown */}
      {expanded && (
        <div className="border-t border-border bg-muted/20 px-4 py-3.5 text-xs">
          {isDetailLoading && !detail ? (
            <div className="space-y-2">
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-4 w-1/2" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : detail ? (
            <div className="space-y-3">
              {/* Tickets & F&B Line Items */}
              {detail.items.length > 0 ? (
                <div className="space-y-1.5">
                  <p className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                    Tickets &amp; Add-ons ({detail.items.length})
                  </p>
                  <div className="divide-y divide-border rounded-lg border border-border bg-card">
                    {detail.items.map((item, idx) => {
                      const isFnb = item.category === "food_and_beverage";
                      return (
                        <div
                          key={`${item.name}-${idx}`}
                          className="flex items-center justify-between gap-3 px-3 py-2"
                        >
                          <div className="flex min-w-0 flex-1 items-center gap-2">
                            {isFnb ? (
                              <Utensils className="h-3.5 w-3.5 shrink-0 text-teal-600" />
                            ) : (
                              <Ticket className="h-3.5 w-3.5 shrink-0 text-purple-600" />
                            )}
                            <span className="truncate font-medium text-foreground">
                              {item.name}
                            </span>
                            {item.quantity > 1 && (
                              <span className="text-muted-foreground tabular-nums">
                                ×{item.quantity}
                              </span>
                            )}
                          </div>
                          <span className="shrink-0 font-semibold tabular-nums text-foreground">
                            {formatINR(item.line_total, { showDecimals: true })}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <p className="rounded-lg border border-dashed border-border bg-card px-3 py-2 text-muted-foreground">
                  Summary booking captured ({detail.detail_level.replaceAll("_", " ")}).
                  Upload a District PDF summary or inspect in drawer to review.
                </p>
              )}

              {/* Fee & Discount Summary */}
              <div className="grid grid-cols-1 gap-2 rounded-lg border border-border bg-card p-3 sm:grid-cols-3">
                <div>
                  <span className="text-muted-foreground">Convenience fee</span>
                  <p className="font-semibold tabular-nums text-amber-700 dark:text-amber-400">
                    {formatINR(convFee, { showDecimals: true })}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">Taxes (GST)</span>
                  <p className="font-semibold tabular-nums text-foreground">
                    {formatINR(taxes, { showDecimals: true })}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    {detail.discounts.total_discount > 0
                      ? "Discounts"
                      : "Total fees & tax"}
                  </span>
                  <p
                    className={cn(
                      "font-semibold tabular-nums",
                      detail.discounts.total_discount > 0
                        ? "text-emerald-600 dark:text-emerald-400"
                        : "text-foreground"
                    )}
                  >
                    {detail.discounts.total_discount > 0
                      ? `-${formatINR(detail.discounts.total_discount, { showDecimals: true })}`
                      : formatINR(computeTotalCharges(detail.charges), {
                          showDecimals: true,
                        })}
                  </p>
                </div>
              </div>

              <Separator />

              {/* Footer Actions: PDFs & Drawer */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                  {eventMeta.districtOrderId && (
                    <span className="font-mono">
                      Order #{eventMeta.districtOrderId}
                    </span>
                  )}
                  {detail.payment_method && (
                    <span>· Paid via {detail.payment_method}</span>
                  )}
                  {eventMeta.bundleEmails && eventMeta.bundleEmails > 1 && (
                    <Badge variant="secondary" className="h-5 text-[10px] font-normal">
                      {eventMeta.bundleEmails} emails bundled
                    </Badge>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {(detail.source_pdfs ?? []).map((pdf) => (
                    <Button
                      key={pdf.sha256}
                      asChild
                      variant="outline"
                      size="xs"
                      className="gap-1"
                    >
                      <a
                        href={getBillPdfUrl(detail.id, pdf.sha256)}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <FileText className="h-3 w-3" />
                        <span className="max-w-[140px] truncate">
                          {pdf.label}
                        </span>
                        <ExternalLink className="h-2.5 w-2.5" />
                      </a>
                    </Button>
                  ))}

                  <Button
                    type="button"
                    size="xs"
                    variant="secondary"
                    onClick={() => onOpenDrawer(bill.id)}
                    className="gap-1.5"
                  >
                    <PanelRightOpen className="h-3 w-3" />
                    <span>Open Drawer</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
