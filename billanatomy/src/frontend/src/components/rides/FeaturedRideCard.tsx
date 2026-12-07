"use client";

import {
  AlertTriangle,
  Car,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  PanelRightOpen,
} from "lucide-react";

import { DetailLevelBadge } from "@/components/bills/DetailLevelBadge";
import { RideRouteTimeline } from "@/components/bills/RideRouteTimeline";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { useBillDetail } from "@/hooks";
import { getBillPdfUrl } from "@/lib/api";
import { getServiceMeta } from "@/lib/constants";
import {
  cn,
  computeTotalCharges,
  computeUpfrontDiscount,
  extractRideMetadata,
  formatBillDisplayDate,
  formatINR,
} from "@/lib/utils";
import type { BillCharges, BillSummary } from "@/types";

const RIDE_CHARGE_ROWS: Array<{ key: keyof BillCharges; label: string }> = [
  { key: "surge_fee", label: "Surge fee" },
  { key: "convenience_fee", label: "Booking / Access fee" },
  { key: "platform_fee", label: "Platform fee" },
  { key: "other_charges", label: "Insurance / Tolls / Other" },
  { key: "taxes", label: "Taxes (GST)" },
  { key: "tip", label: "Driver tip" },
];

interface FeaturedRideCardProps {
  bills?: BillSummary[];
  selectedBillId: string | null;
  onSelectBillId: (billId: string) => void;
  onOpenDrawer: (billId: string) => void;
  isLoadingList?: boolean;
  className?: string;
}

export function FeaturedRideCard({
  bills = [],
  selectedBillId,
  onSelectBillId,
  onOpenDrawer,
  isLoadingList = false,
  className,
}: FeaturedRideCardProps) {
  const activeIdx =
    selectedBillId && bills.length > 0
      ? Math.max(
          0,
          bills.findIndex((b) => b.id === selectedBillId)
        )
      : 0;
  const activeSummary = bills[activeIdx] ?? null;
  const effectiveId = activeSummary?.id ?? null;

  const { data: bill, isLoading: isDetailLoading } = useBillDetail(effectiveId);

  const isLoading =
    isLoadingList || (Boolean(effectiveId) && isDetailLoading && !bill);
  const serviceMeta = bill ? getServiceMeta(bill.source_service) : undefined;

  const canStepPrev = activeIdx > 0;
  const canStepNext = activeIdx >= 0 && activeIdx < bills.length - 1;

  const rideMeta = bill ? extractRideMetadata(bill.metadata) : null;
  const itemsSubtotal = bill
    ? bill.items.reduce((sum, item) => sum + item.line_total, 0)
    : 0;
  const totalCharges = bill ? computeTotalCharges(bill.charges) : 0;
  const upfrontDiscount = bill ? computeUpfrontDiscount(bill) : 0;
  const expectedTotal = itemsSubtotal + totalCharges - upfrontDiscount;
  const isReconciled = bill
    ? Math.abs(expectedTotal - bill.total_paid) <= 1.0
    : false;
  const nonZeroCharges = bill
    ? RIDE_CHARGE_ROWS.filter(({ key }) => bill.charges[key] > 0)
    : [];
  const sourcePdfs = bill?.source_pdfs ?? [];
  const receiptPdfUrl =
    typeof bill?.metadata?.receipt_pdf_url === "string"
      ? bill.metadata.receipt_pdf_url
      : null;

  return (
    <Card className={cn("flex flex-col justify-between", className)}>
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1">
            <CardTitle className="flex items-center gap-2 text-base font-semibold">
              {serviceMeta && (
                <span
                  className="h-2.5 w-2.5 shrink-0 rounded-full border border-black/10"
                  style={{ backgroundColor: serviceMeta.color }}
                  aria-hidden="true"
                />
              )}
              <span className="truncate">
                {bill
                  ? bill.canonical_merchant || bill.merchant_name
                  : activeSummary
                    ? activeSummary.canonical_merchant || activeSummary.merchant_name
                    : "Trip spotlight"}
              </span>
              {rideMeta?.distanceKm && bill && bill.total_paid > 0 && (
                <Badge
                  variant="outline"
                  className="h-5 px-1.5 text-[11px] font-medium tabular-nums"
                >
                  {formatINR(bill.total_paid / rideMeta.distanceKm, {
                    showDecimals: true,
                  })}
                  /km
                </Badge>
              )}
            </CardTitle>
            <CardDescription className="truncate">
              {bill
                ? `${formatBillDisplayDate(bill.order_date, {
                    hasTime: bill.order_date_has_time !== false,
                    variant: "short",
                  })}${bill.order_ref ? ` · #${bill.order_ref}` : ""}`
                : "Step through trips or click any ride below to inspect full route & fare"}
            </CardDescription>
          </div>

          {bills.length > 1 && (
            <div className="flex shrink-0 items-center gap-1 rounded-lg border border-border bg-muted/40 p-0.5">
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                disabled={!canStepPrev}
                onClick={() => {
                  const prev = bills[activeIdx - 1];
                  if (prev) onSelectBillId(prev.id);
                }}
                aria-label="Newer ride"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </Button>
              <span className="px-1 text-[11px] font-medium tabular-nums text-muted-foreground">
                {activeIdx + 1}/{bills.length}
              </span>
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                disabled={!canStepNext}
                onClick={() => {
                  const next = bills[activeIdx + 1];
                  if (next) onSelectBillId(next.id);
                }}
                aria-label="Older ride"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          )}
        </div>
      </CardHeader>

      <CardContent className="flex-1 space-y-3.5">
        {isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-28 w-full rounded-xl" />
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
            <Skeleton className="h-9 w-full" />
          </div>
        ) : !bill ? (
          <div className="flex h-60 flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/20 px-4 text-center">
            <Car className="mb-2 h-5 w-5 text-muted-foreground" />
            <p className="text-sm font-medium text-foreground">
              No ride receipt to preview
            </p>
            <p className="mt-1 max-w-xs text-xs text-muted-foreground">
              Once Uber trips are synced or uploaded, pickup/drop routes, plate,
              driver rating, and fare breakdown appear here.
            </p>
          </div>
        ) : (
          <>
            {rideMeta && (
              <RideRouteTimeline
                ride={rideMeta}
                compact
                showHeaderBadges
                showDriverRow
              />
            )}

            {/* Fare & Charges */}
            {(bill.items.length > 0 ||
              nonZeroCharges.length > 0 ||
              bill.discounts.total_discount > 0) && (
              <div className="space-y-1.5 rounded-lg border border-border/70 bg-muted/25 p-3 text-xs">
                {bill.items.map((item, idx) => (
                  <div
                    key={`${item.name}-${idx}`}
                    className="flex items-center justify-between gap-2"
                  >
                    <span className="truncate text-foreground">{item.name}</span>
                    <span className="shrink-0 font-medium tabular-nums text-foreground">
                      {formatINR(item.line_total, { showDecimals: true })}
                    </span>
                  </div>
                ))}

                {nonZeroCharges.map(({ key, label }) => (
                  <div
                    key={key}
                    className="flex items-center justify-between gap-2"
                  >
                    <span className="text-muted-foreground">{label}</span>
                    <span className="tabular-nums text-muted-foreground">
                      {formatINR(bill.charges[key], { showDecimals: true })}
                    </span>
                  </div>
                ))}

                {bill.discounts.total_discount > 0 && (
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-emerald-700 dark:text-emerald-400">
                      Promotion
                      {bill.discounts.coupon_code
                        ? ` (${bill.discounts.coupon_code})`
                        : ""}
                    </span>
                    <span className="font-medium tabular-nums text-emerald-700 dark:text-emerald-400">
                      -
                      {formatINR(bill.discounts.total_discount, {
                        showDecimals: true,
                      })}
                    </span>
                  </div>
                )}
              </div>
            )}

            <Separator />

            {/* Total Paid & Status */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-foreground">
                  Total paid
                </span>
                <span className="text-lg font-bold tracking-tight tabular-nums text-foreground">
                  {formatINR(bill.total_paid, { showDecimals: true })}
                </span>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <DetailLevelBadge level={bill.detail_level} />
                  {bill.items.length > 0 && isReconciled && (
                    <Badge
                      variant="outline"
                      className="gap-1 border-emerald-200 bg-emerald-50 text-[11px] font-normal text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      <span>
                        {bill.payment_method
                          ? `Paid via ${bill.payment_method}`
                          : "Matched receipt"}
                      </span>
                    </Badge>
                  )}
                  {bill.items.length > 0 && !isReconciled && (
                    <Badge
                      variant="outline"
                      className="gap-1 border-amber-200 bg-amber-50 text-[11px] font-normal text-amber-800 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
                    >
                      <AlertTriangle className="h-3 w-3" />
                      <span>Check diff</span>
                    </Badge>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {sourcePdfs.length > 0 ? (
                    <Button
                      asChild
                      variant="outline"
                      size="xs"
                      className="gap-1"
                    >
                      <a
                        href={getBillPdfUrl(bill.id, sourcePdfs[0].sha256)}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <FileText className="h-3 w-3" />
                        <span>
                          {sourcePdfs.length > 1
                            ? `PDF (${sourcePdfs.length})`
                            : "PDF"}
                        </span>
                        <ExternalLink className="h-2.5 w-2.5" />
                      </a>
                    </Button>
                  ) : receiptPdfUrl ? (
                    <Button
                      asChild
                      variant="outline"
                      size="xs"
                      className="gap-1"
                    >
                      <a
                        href={receiptPdfUrl}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        <FileText className="h-3 w-3" />
                        <span>Receipt PDF</span>
                        <ExternalLink className="h-2.5 w-2.5" />
                      </a>
                    </Button>
                  ) : null}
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
          </>
        )}
      </CardContent>
    </Card>
  );
}
