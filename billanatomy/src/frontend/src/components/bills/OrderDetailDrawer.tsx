"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FileText,
  Loader2,
  Mail,
  PenLine,
  Receipt,
  Save,
  Tag,
} from "lucide-react";
import { useSWRConfig } from "swr";

import { DetailLevelBadge } from "@/components/bills/DetailLevelBadge";
import { RideRouteTimeline } from "@/components/bills/RideRouteTimeline";
import { StarRating } from "@/components/bills/StarRating";
import { PageSkeleton } from "@/components/dashboard/LoadingSkeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import {
  SYSTEM_STATUS_SWR_KEY,
  isBillsCacheKey,
  useBillDetail,
} from "@/hooks";
import { getApiErrorMessage, getBillPdfUrl, updateBill } from "@/lib/api";
import { getServiceMeta, VERTICAL_META } from "@/lib/constants";
import {
  computeTotalCharges,
  computeUpfrontDiscount,
  extractRideMetadata,
  formatBillDisplayDate,
  formatINR,
} from "@/lib/utils";
import type { Bill, BillCharges, Vertical } from "@/types";

function formatPdfSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return "";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${Math.round(bytes / 1024)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

interface OrderDetailDrawerProps {
  billId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onBillUpdated?: (updated: Bill) => void;
}

const CHARGE_ROWS: Array<{ key: keyof BillCharges; label: string }> = [
  { key: "delivery_fee", label: "Delivery fee" },
  { key: "platform_fee", label: "Platform fee" },
  { key: "handling_fee", label: "Handling fee" },
  { key: "small_cart_fee", label: "Small cart fee" },
  { key: "packaging_fee", label: "Packaging fee" },
  { key: "surge_fee", label: "Surge fee" },
  { key: "convenience_fee", label: "Convenience fee" },
  { key: "shipping_fee", label: "Shipping fee" },
  { key: "taxes", label: "Taxes (GST)" },
  { key: "tip", label: "Tip" },
  { key: "other_charges", label: "Other charges" },
];

const METADATA_DISPLAY_LABELS: Record<string, string> = {
  store_name: "Dark store",
  delivery_address: "Delivered to",
  pickup: "Pickup",
  drop: "Drop",
  pickup_time: "Pickup time",
  drop_time: "Drop time",
  distance_km: "Distance (km)",
  duration_minutes: "Duration (min)",
  license_plate: "License plate",
  driver_name: "Driver",
  driver_rating: "Driver rating",
  vehicle_type: "Ride type",
  venue: "Venue",
  event_name: "Event",
  event_type: "Event type",
  event_date: "Showtime",
  seats: "Seats",
  screen: "Screen",
  ticket_count: "Tickets",
  booking_id: "Booking ID",
  district_order_id: "Booking Order ID",
  district_bundle_emails: "Bundled emails",
  district_bundle_pdfs: "Bundled PDFs",
  restaurant_address: "Outlet address",
  invoice_source: "Invoice capture",
  mrp_savings: "MRP savings",
  inclusive_tax_breakup: "GST (included in items)",
};

const RIDE_TIMELINE_META_KEYS = new Set<string>([
  "pickup",
  "drop",
  "pickup_time",
  "drop_time",
  "distance_km",
  "duration_minutes",
  "license_plate",
  "driver_name",
  "driver_rating",
  "vehicle_type",
]);

function OrderReviewForm({
  bill,
  onSaved,
}: {
  bill: Bill;
  onSaved: (updated: Bill) => void;
}) {
  const [rating, setRating] = useState<number | null>(bill.user_rating ?? null);
  const [notes, setNotes] = useState(bill.user_notes ?? "");
  const [tagsText, setTagsText] = useState(bill.user_tags.join(", "));
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saveNotice, setSaveNotice] = useState("");

  const handleSaveReview = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaveError("");
    setSaveNotice("");
    setIsSaving(true);
    try {
      const parsedTags = tagsText
        .split(",")
        .map((tag) => tag.trim().toLowerCase())
        .filter((tag, idx, arr) => tag.length > 0 && arr.indexOf(tag) === idx);

      const updated = await updateBill(bill.id, {
        user_rating: rating,
        user_notes: notes.trim() ? notes.trim() : null,
        user_tags: parsedTags,
        is_reviewed: true,
      });
      setSaveNotice("Review saved.");
      onSaved(updated);
    } catch (err) {
      setSaveError(getApiErrorMessage(err, "Failed to save bill review."));
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <form onSubmit={(e) => void handleSaveReview(e)} className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-muted-foreground">
          Rating
        </span>
        <StarRating value={rating} onChange={setRating} size="md" />
      </div>

      <div className="space-y-1.5">
        <label
          htmlFor={`bill-tags-${bill.id}`}
          className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground"
        >
          <Tag className="h-3.5 w-3.5" />
          <span>Tags (comma-separated)</span>
        </label>
        <Input
          id={`bill-tags-${bill.id}`}
          value={tagsText}
          onChange={(e) => setTagsText(e.target.value)}
          placeholder="e.g. office, late-night, worth-it"
        />
      </div>

      <div className="space-y-1.5">
        <label
          htmlFor={`bill-notes-${bill.id}`}
          className="text-xs font-medium text-muted-foreground"
        >
          Notes
        </label>
        <Textarea
          id={`bill-notes-${bill.id}`}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Add order notes or discrepancy details…"
          rows={3}
        />
      </div>

      {saveError && (
        <p className="text-xs text-destructive">{saveError}</p>
      )}
      {saveNotice && (
        <p className="text-xs text-emerald-600 dark:text-emerald-400">
          {saveNotice}
        </p>
      )}

      <div className="flex items-center justify-between gap-2 pt-1">
        <Badge variant="outline" className="text-[11px] font-normal">
          {bill.is_reviewed ? "Reviewed" : "Unreviewed"}
        </Badge>
        <Button type="submit" size="sm" disabled={isSaving} className="gap-1.5">
          {isSaving ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <Save className="h-3.5 w-3.5" />
          )}
          <span>{isSaving ? "Saving…" : "Save Review"}</span>
        </Button>
      </div>
    </form>
  );
}

export function OrderDetailDrawer({
  billId,
  open,
  onOpenChange,
  onBillUpdated,
}: OrderDetailDrawerProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const {
    data: bill,
    isLoading,
    error,
    mutate,
  } = useBillDetail(open ? billId : null);

  useEffect(() => {
    if (open && billId) {
      void mutate();
    }
  }, [open, billId, mutate]);

  const serviceMeta = bill ? getServiceMeta(bill.source_service) : undefined;
  const verticalMeta = bill
    ? VERTICAL_META[bill.vertical as Vertical]
    : undefined;
  const serviceColor =
    serviceMeta?.color ?? verticalMeta?.color ?? "#A3A3A3";

  const handleSaved = (updated: Bill) => {
    void mutate(updated, { revalidate: false });
    void mutateGlobal(isBillsCacheKey);
    void mutateGlobal(SYSTEM_STATUS_SWR_KEY);
    onBillUpdated?.(updated);
  };

  const renderBillBody = (data: Bill) => {
    const itemsSubtotal = data.items.reduce(
      (sum, item) => sum + item.line_total,
      0
    );
    const totalCharges = computeTotalCharges(data.charges);
    const upfrontDiscount = computeUpfrontDiscount(data);
    const expectedTotal = itemsSubtotal + totalCharges - upfrontDiscount;
    const isReconciled = Math.abs(expectedTotal - data.total_paid) <= 1.0;

    const activeChargeRows = CHARGE_ROWS.filter(
      ({ key }) => data.charges[key] > 0
    );
    const hasDiscounts =
      Boolean(data.discounts.coupon_code) ||
      data.discounts.coupon_discount > 0 ||
      data.discounts.cashback > 0 ||
      data.discounts.other_discount > 0 ||
      data.discounts.total_discount > 0;

    const rideMeta = extractRideMetadata(data.metadata);
    const hasRideTimeline =
      data.vertical === "rides" &&
      Boolean(
        rideMeta.pickup ||
          rideMeta.drop ||
          rideMeta.licensePlate ||
          rideMeta.driverName ||
          rideMeta.distanceKm ||
          rideMeta.durationMinutes ||
          rideMeta.vehicleType
      );

    const metaEntries = Object.entries(data.metadata ?? {}).filter(
      ([key, value]) =>
        key in METADATA_DISPLAY_LABELS &&
        !(hasRideTimeline && RIDE_TIMELINE_META_KEYS.has(key)) &&
        value !== null &&
        value !== undefined &&
        String(value).trim().length > 0
    );
    const invoiceLinkUrl =
      typeof data.metadata?.invoice_link_url === "string"
        ? data.metadata.invoice_link_url
        : null;
    const receiptPdfUrl =
      typeof data.metadata?.receipt_pdf_url === "string"
        ? data.metadata.receipt_pdf_url
        : null;
    const receiptPdfEmailUrl =
      typeof data.metadata?.receipt_pdf_email_url === "string"
        ? data.metadata.receipt_pdf_email_url
        : null;
    const receiptPdfRequiresAuth =
      data.metadata?.receipt_pdf_requires_auth === true;
    const sourcePdfs = data.source_pdfs ?? [];
    const fallbackPdfSha =
      typeof data.metadata?.pdf_sha256 === "string" &&
      data.metadata.pdf_sha256.length === 64
        ? data.metadata.pdf_sha256
        : null;
    const fallbackPdfName =
      typeof data.metadata?.pdf_filename === "string" &&
      data.metadata.pdf_filename.trim().length > 0
        ? data.metadata.pdf_filename
        : data.source_file_path;

    return (
      <div className="space-y-5 px-4 pb-6">
        {/* Hero Total & Status Strip */}
        <div className="flex items-center justify-between gap-3 rounded-xl border border-border bg-muted/35 p-4">
          <div>
            <p className="text-xs text-muted-foreground">Total Paid</p>
            <p className="text-2xl font-bold tracking-tight tabular-nums text-foreground">
              {formatINR(data.total_paid, { showDecimals: true })}
            </p>
            {data.payment_method && (
              <p className="mt-0.5 text-xs text-muted-foreground">
                Paid via {data.payment_method}
              </p>
            )}
          </div>
          <div className="flex flex-col items-end gap-1.5">
            <DetailLevelBadge level={data.detail_level} />
            {data.order_ref && (
              <span className="font-mono text-[11px] text-muted-foreground">
                #{data.order_ref}
              </span>
            )}
            {sourcePdfs.length > 0 ? (
              <a
                href={getBillPdfUrl(data.id, sourcePdfs[0].sha256)}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary transition-colors hover:bg-primary/15"
              >
                <FileText className="h-3 w-3" />
                <span>
                  {sourcePdfs.length > 1
                    ? `View PDF (${sourcePdfs.length})`
                    : "View PDF"}
                </span>
                <ExternalLink className="h-2.5 w-2.5" />
              </a>
            ) : receiptPdfUrl ? (
              <a
                href={receiptPdfUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary transition-colors hover:bg-primary/15"
              >
                <FileText className="h-3 w-3" />
                <span>Download Receipt PDF</span>
                <ExternalLink className="h-2.5 w-2.5" />
              </a>
            ) : null}
          </div>
        </div>

        {/* 0. Ride Trip & Route Details (for Rides) */}
        {hasRideTimeline && (
          <>
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                  Trip &amp; Route Details
                </h4>
                {rideMeta.distanceKm && data.total_paid > 0 && (
                  <span className="text-xs font-medium tabular-nums text-muted-foreground">
                    {formatINR(data.total_paid / rideMeta.distanceKm, {
                      showDecimals: true,
                    })}
                    /km
                  </span>
                )}
              </div>
              <RideRouteTimeline ride={rideMeta} />
            </section>
            <Separator />
          </>
        )}

        {/* 1. Items */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
              Items ({data.items.length})
            </h4>
            {data.items.length > 0 && (
              <span className="text-xs font-medium tabular-nums text-foreground">
                {formatINR(itemsSubtotal, { showDecimals: true })}
              </span>
            )}
          </div>

          {data.items.length === 0 ? (
            <div className="rounded-lg border border-dashed border-amber-300/80 bg-amber-50/35 p-3 text-xs text-amber-900 dark:border-amber-800/70 dark:bg-amber-950/20 dark:text-amber-300">
              {data.vertical === "quick_commerce" &&
              data.detail_level === "totals_only" ? (
                invoiceLinkUrl ? (
                  <>
                    Summary email captured with an invoice link. Run{" "}
                    <strong>Full Re-sync</strong> in Settings or upload the
                    Blinkit PDF invoice to extract itemized groceries and cart
                    fees.
                  </>
                ) : (
                  <>
                    Summary-only order (Totals only). Upload the Blinkit PDF
                    invoice to extract itemized groceries, handling fees, and
                    small-cart fees.
                  </>
                )
              ) : (
                <>
                  No line items extracted for this bill (
                  {data.detail_level.replaceAll("_", " ")}).
                </>
              )}
            </div>
          ) : (
            <div className="divide-y divide-border rounded-xl border border-border bg-card">
              {data.items.map((item, idx) => (
                <div
                  key={`${item.name}-${idx}`}
                  className="flex items-start justify-between gap-3 px-3.5 py-2.5 text-sm"
                >
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-foreground">{item.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {item.quantity} ×{" "}
                      {formatINR(item.unit_price, { showDecimals: true })}
                      {item.category ? ` · ${item.category}` : ""}
                    </p>
                  </div>
                  <span className="shrink-0 font-medium tabular-nums text-foreground">
                    {formatINR(item.line_total, { showDecimals: true })}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        <Separator />

        {/* 2. Charges */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
              Charges &amp; Taxes
            </h4>
            <span className="text-xs font-medium tabular-nums text-foreground">
              {formatINR(totalCharges, { showDecimals: true })}
            </span>
          </div>

          {activeChargeRows.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No extra fees or taxes recorded.
            </p>
          ) : (
            <div className="space-y-1.5 rounded-xl border border-border bg-card p-3.5 text-sm">
              {activeChargeRows.map(({ key, label }) => (
                <div
                  key={key}
                  className="flex items-center justify-between gap-2"
                >
                  <span className="text-muted-foreground">
                    {key === "other_charges" && data.vertical === "rides"
                      ? "Insurance / Tolls / Other"
                      : label}
                  </span>
                  <span className="font-medium tabular-nums text-foreground">
                    {formatINR(data.charges[key], { showDecimals: true })}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* 3. Discounts */}
        {hasDiscounts && (
          <>
            <Separator />
            <section className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
                  Discounts &amp; Savings
                </h4>
                {data.discounts.coupon_code && (
                  <Badge variant="secondary" className="font-mono text-[11px]">
                    {data.discounts.coupon_code}
                  </Badge>
                )}
              </div>
              <div className="space-y-1.5 rounded-xl border border-border bg-card p-3.5 text-sm">
                {data.discounts.coupon_discount > 0 && (
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Coupon discount</span>
                    <span className="font-medium tabular-nums text-emerald-600 dark:text-emerald-400">
                      -{formatINR(data.discounts.coupon_discount, { showDecimals: true })}
                    </span>
                  </div>
                )}
                {data.discounts.other_discount > 0 && (
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Other discount</span>
                    <span className="font-medium tabular-nums text-emerald-600 dark:text-emerald-400">
                      -{formatINR(data.discounts.other_discount, { showDecimals: true })}
                    </span>
                  </div>
                )}
                {data.discounts.cashback > 0 && (
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Cashback</span>
                    <span className="font-medium tabular-nums text-emerald-600 dark:text-emerald-400">
                      {formatINR(data.discounts.cashback, { showDecimals: true })}
                    </span>
                  </div>
                )}
                <div className="flex items-center justify-between border-t border-border/60 pt-1.5 font-medium">
                  <span className="text-foreground">Total discounts</span>
                  <span className="tabular-nums text-emerald-600 dark:text-emerald-400">
                    -{formatINR(data.discounts.total_discount, { showDecimals: true })}
                  </span>
                </div>
              </div>
            </section>
          </>
        )}

        <Separator />

        {/* 4. Total Reconciliation */}
        <section className="space-y-2">
          <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
            Reconciliation
          </h4>
          <div className="space-y-1.5 rounded-xl border border-border bg-card p-3.5 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">
                Items + Charges − Upfront Discounts
              </span>
              <span className="font-medium tabular-nums text-foreground">
                {formatINR(expectedTotal, { showDecimals: true })}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Total Paid</span>
              <span className="font-semibold tabular-nums text-foreground">
                {formatINR(data.total_paid, { showDecimals: true })}
              </span>
            </div>
            <div className="flex items-center gap-1.5 pt-1">
              {data.items.length === 0 && totalCharges === 0 ? (
                <span className="text-muted-foreground">
                  Summary-only capture (awaiting full invoice breakdown).
                </span>
              ) : isReconciled ? (
                <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>Line items and charges match total paid</span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  <span>
                    Difference of{" "}
                    {formatINR(Math.abs(expectedTotal - data.total_paid), {
                      showDecimals: true,
                    })}{" "}
                    detected
                  </span>
                </span>
              )}
            </div>
          </div>
        </section>

        <Separator />

        {/* 5. Source & Context Metadata */}
        <section className="space-y-2.5">
          <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
            Source &amp; Context
          </h4>
          <div className="space-y-2 rounded-xl border border-border bg-card p-3.5 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="text-muted-foreground">Capture source</span>
              <span className="inline-flex items-center gap-1 font-medium capitalize text-foreground">
                {data.source_type === "pdf" ? (
                  <FileText className="h-3.5 w-3.5" />
                ) : data.source_type === "manual" ? (
                  <PenLine className="h-3.5 w-3.5" />
                ) : (
                  <Mail className="h-3.5 w-3.5" />
                )}
                <span>{data.source_type}</span>
                {data.parser_version ? ` (${data.parser_version})` : ""}
              </span>
            </div>
            {sourcePdfs.length > 0 ? (
              <div className="space-y-1.5 pt-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">
                    {sourcePdfs.length > 1
                      ? `PDF Documents (${sourcePdfs.length})`
                      : "PDF Document"}
                  </span>
                  <span className="text-[11px] text-muted-foreground">
                    Stored in DB · Click to view
                  </span>
                </div>
                <div className="space-y-1.5">
                  {sourcePdfs.map((pdf) => (
                    <a
                      key={pdf.sha256}
                      href={getBillPdfUrl(data.id, pdf.sha256)}
                      target="_blank"
                      rel="noopener noreferrer"
                      title={
                        pdf.original_filename &&
                        pdf.original_filename !== pdf.filename
                          ? `Original attachment: ${pdf.original_filename}`
                          : pdf.filename
                      }
                      className="flex items-center justify-between gap-2 rounded-lg border border-border bg-muted/30 px-2.5 py-2 transition-colors hover:border-primary/40 hover:bg-muted/60"
                    >
                      <div className="flex min-w-0 flex-1 items-center gap-2">
                        <FileText className="h-3.5 w-3.5 shrink-0 text-primary" />
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-mono text-[11px] font-medium text-primary hover:underline">
                            {pdf.filename}
                          </p>
                          <p className="text-[10px] text-muted-foreground">
                            {pdf.label}
                            {pdf.size_bytes > 0
                              ? ` · ${formatPdfSize(pdf.size_bytes)}`
                              : ""}
                          </p>
                        </div>
                      </div>
                      <ExternalLink className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    </a>
                  ))}
                </div>
              </div>
            ) : fallbackPdfName && fallbackPdfSha ? (
              <div className="flex items-center justify-between gap-3">
                <span className="shrink-0 text-muted-foreground">
                  PDF Document
                </span>
                <a
                  href={getBillPdfUrl(data.id, fallbackPdfSha)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex max-w-[260px] items-center gap-1 truncate font-mono text-[11px] text-primary hover:underline"
                >
                  <span className="truncate">{fallbackPdfName}</span>
                  <ExternalLink className="h-3 w-3 shrink-0" />
                </a>
              </div>
            ) : data.source_file_path ? (
              <div className="flex items-center justify-between gap-3">
                <span className="shrink-0 text-muted-foreground">File</span>
                <span className="truncate font-mono text-[11px] text-foreground">
                  {data.source_file_path}
                </span>
              </div>
            ) : null}
            {sourcePdfs.length === 0 && receiptPdfUrl && (
              <div className="space-y-1.5 pt-0.5">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Receipt PDF Link</span>
                  {receiptPdfEmailUrl && receiptPdfEmailUrl !== receiptPdfUrl && (
                    <a
                      href={receiptPdfEmailUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[11px] text-muted-foreground hover:text-primary hover:underline"
                    >
                      <span>Email button</span>
                      <ExternalLink className="h-2.5 w-2.5" />
                    </a>
                  )}
                </div>
                <a
                  href={receiptPdfUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center justify-between gap-2 rounded-lg border border-border bg-muted/30 px-2.5 py-2 transition-colors hover:border-primary/40 hover:bg-muted/60"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2">
                    <FileText className="h-3.5 w-3.5 shrink-0 text-primary" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-mono text-[11px] font-medium text-primary hover:underline">
                        Download Trip Receipt PDF
                      </p>
                      <p className="text-[10px] text-muted-foreground">
                        {receiptPdfRequiresAuth
                          ? "Sign in to Uber in browser to view/download PDF"
                          : "Direct Uber PDF link"}
                      </p>
                    </div>
                  </div>
                  <ExternalLink className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                </a>
              </div>
            )}
            {data.source_email_id && (
              <div className="flex items-center justify-between gap-3">
                <span className="shrink-0 text-muted-foreground">Gmail ID</span>
                <a
                  href={`https://mail.google.com/mail/u/0/#all/${encodeURIComponent(data.source_email_id)}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Open source email in Gmail"
                  className="inline-flex items-center gap-1 truncate font-mono text-[11px] text-foreground hover:text-primary hover:underline"
                >
                  <span className="truncate">{data.source_email_id}</span>
                  <ExternalLink className="h-3 w-3 shrink-0 text-muted-foreground" />
                </a>
              </div>
            )}
            {metaEntries.map(([key, value]) => (
              <div key={key} className="flex items-start justify-between gap-3">
                <span className="shrink-0 text-muted-foreground">
                  {METADATA_DISPLAY_LABELS[key]}
                </span>
                <span className="text-right font-medium text-foreground">
                  {(key === "mrp_savings" || key === "inclusive_tax_breakup") &&
                  typeof value === "number"
                    ? formatINR(value, { showDecimals: true })
                    : String(value)}
                </span>
              </div>
            ))}
            {invoiceLinkUrl && invoiceLinkUrl !== receiptPdfUrl && (
              <div className="flex items-center justify-between gap-3 pt-1">
                <span className="shrink-0 text-muted-foreground">
                  Invoice link
                </span>
                <a
                  href={invoiceLinkUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex max-w-[240px] items-center gap-1 truncate text-primary hover:underline"
                >
                  <span className="truncate">{invoiceLinkUrl}</span>
                  <ExternalLink className="h-3 w-3 shrink-0" />
                </a>
              </div>
            )}
          </div>
        </section>

        <Separator />

        {/* 6. User Review */}
        <section className="space-y-2.5">
          <h4 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
            Review &amp; Tags
          </h4>
          <OrderReviewForm
            key={`${data.id}-${data.updated_at}`}
            bill={data}
            onSaved={handleSaved}
          />
        </section>
      </div>
    );
  };

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        className="w-full overflow-y-auto p-0 sm:max-w-[480px]"
      >
        <SheetHeader className="border-b border-border bg-card/95 p-4 pr-12">
          <div className="flex items-center gap-2">
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-full border border-black/10"
              style={{ backgroundColor: serviceColor }}
              aria-hidden="true"
            />
            <span className="text-xs font-medium text-muted-foreground">
              {serviceMeta?.label ?? bill?.source_service ?? "Bill"} ·{" "}
              {verticalMeta?.label ?? bill?.vertical ?? ""}
            </span>
          </div>
          <SheetTitle className="flex items-center gap-2 text-lg font-semibold">
            <Receipt className="h-4 w-4 shrink-0 text-muted-foreground" />
            <span className="truncate">
              {bill
                ? bill.canonical_merchant || bill.merchant_name
                : "Order Details"}
            </span>
          </SheetTitle>
          <SheetDescription>
            {bill
              ? formatBillDisplayDate(bill.order_date, {
                  hasTime: bill.order_date_has_time !== false,
                  variant: "long",
                })
              : "Loading itemized bill breakdown…"}
          </SheetDescription>
        </SheetHeader>

        {isLoading ? (
          <div className="p-4">
            <PageSkeleton variant="detail" />
          </div>
        ) : error ? (
          <div className="space-y-3 p-4">
            <p className="text-sm text-destructive">
              {getApiErrorMessage(error, "Unable to load bill details.")}
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void mutate()}
            >
              Retry
            </Button>
          </div>
        ) : bill ? (
          <div className="pt-4">{renderBillBody(bill)}</div>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
