import { format, formatDistanceToNow, isValid, parseISO } from "date-fns";

import type { Bill, BillCharges } from "@/types";

export { cn } from "cn";

const inrWholeFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

const inrDecimalFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/**
 * Format a numeric value as Indian Rupees (e.g., ₹1,42,000).
 */
export function formatINR(
  amount: number,
  options: { showDecimals?: boolean } = {}
): string {
  if (!Number.isFinite(amount)) {
    return "₹0";
  }
  const formatter = options.showDecimals ? inrDecimalFormatter : inrWholeFormatter;
  return formatter.format(amount);
}

/**
 * Safely parse a Date or ISO timestamp into a valid Date instance.
 */
export function parseSafeDate(value: string | Date): Date | null {
  if (value instanceof Date) {
    return isValid(value) ? value : null;
  }
  const parsed = parseISO(value);
  if (isValid(parsed)) {
    return parsed;
  }
  const fallback = new Date(value);
  return isValid(fallback) ? fallback : null;
}

/**
 * Format a bill date or timestamp into a readable display string.
 */
export function formatBillDate(
  value: string | Date,
  pattern = "MMM d, h:mm a"
): string {
  const date = parseSafeDate(value);
  if (!date) {
    return "Unknown date";
  }
  return format(date, pattern);
}

/**
 * Format a bill date respecting whether the receipt contains an explicit clock time.
 */
export function formatBillDisplayDate(
  value: string | Date,
  options: { hasTime?: boolean; variant?: "short" | "long" } = {}
): string {
  const { hasTime = true, variant = "short" } = options;
  if (!hasTime) {
    return formatBillDate(
      value,
      variant === "long" ? "EEE, MMM d, yyyy" : "MMM d"
    );
  }
  return formatBillDate(
    value,
    variant === "long" ? "EEE, MMM d, yyyy 'at' h:mm a" : "MMM d, h:mm a"
  );
}

/**
 * Format a timestamp relative to the current time (e.g., "5 minutes ago").
 */
export function formatRelativeTime(value: string | Date): string {
  const date = parseSafeDate(value);
  if (!date) {
    return "Never";
  }
  return formatDistanceToNow(date, { addSuffix: true });
}

const MONTH_KEY_RE = /^(\d{4})-(0[1-9]|1[0-2])$/;

export function isValidMonthKey(monthKey: string | null | undefined): monthKey is string {
  return Boolean(monthKey && MONTH_KEY_RE.test(monthKey));
}

export function getCurrentMonthKey(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}`;
}

export function getLocalTimezoneOffsetMinutes(): number {
  return -new Date().getTimezoneOffset();
}

export function shiftMonthKey(monthKey: string, delta: number): string {
  const match = MONTH_KEY_RE.exec(monthKey);
  if (!match) {
    return getCurrentMonthKey();
  }
  const year = Number(match[1]);
  const monthIdx = Number(match[2]) - 1;
  const shifted = new Date(year, monthIdx + delta, 1);
  return `${shifted.getFullYear()}-${String(shifted.getMonth() + 1).padStart(2, "0")}`;
}

export function formatMonthLabel(
  monthKey: string,
  variant: "long" | "short" = "long"
): string {
  const match = MONTH_KEY_RE.exec(monthKey);
  if (!match) {
    return monthKey;
  }
  const date = new Date(Number(match[1]), Number(match[2]) - 1, 1);
  return format(date, variant === "short" ? "MMM yyyy" : "MMMM yyyy");
}

export function getMonthDateBounds(monthKey: string): {
  dateFrom: string;
  dateTo: string;
  label: string;
  shortLabel: string;
} | null {
  const match = MONTH_KEY_RE.exec(monthKey);
  if (!match) {
    return null;
  }
  const year = Number(match[1]);
  const monthIdx = Number(match[2]) - 1;
  const start = new Date(year, monthIdx, 1, 0, 0, 0, 0);
  const end = new Date(year, monthIdx + 1, 0, 23, 59, 59, 999);
  return {
    dateFrom: start.toISOString(),
    dateTo: end.toISOString(),
    label: format(start, "MMMM yyyy"),
    shortLabel: format(start, "MMM yyyy"),
  };
}

export function computeMoMTrend(
  current: number | undefined,
  previous: number | undefined,
  prevShortLabel: string | null
): {
  trend?: string;
  direction: "up" | "down" | "neutral";
} {
  if (
    current === undefined ||
    previous === undefined ||
    previous <= 0 ||
    !prevShortLabel
  ) {
    return { direction: "neutral" };
  }
  const pct = Math.round(((current - previous) / previous) * 100);
  if (pct === 0) {
    return { trend: `0% vs ${prevShortLabel}`, direction: "neutral" };
  }
  const sign = pct > 0 ? "+" : "";
  return {
    trend: `${sign}${pct}% vs ${prevShortLabel}`,
    direction: pct > 0 ? "up" : "down",
  };
}

export function scrollToSection(id: string): void {
  if (typeof document === "undefined") {
    return;
  }
  const el = document.getElementById(id);
  if (el) {
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

export function computeUpfrontDiscount(bill: Pick<Bill, "discounts">): number {
  const itemized =
    bill.discounts.coupon_discount + bill.discounts.other_discount;
  if (itemized > 0) {
    return itemized;
  }
  return Math.max(0, bill.discounts.total_discount - bill.discounts.cashback);
}

export function computeTotalCharges(charges: BillCharges): number {
  return (
    charges.delivery_fee +
    charges.platform_fee +
    charges.handling_fee +
    charges.small_cart_fee +
    charges.packaging_fee +
    charges.surge_fee +
    charges.convenience_fee +
    charges.shipping_fee +
    charges.taxes +
    charges.tip +
    charges.other_charges
  );
}

export interface RideMetadataInfo {
  vehicleType: string | null;
  pickup: string | null;
  drop: string | null;
  pickupTime: string | null;
  dropTime: string | null;
  distanceKm: number | null;
  durationMinutes: number | null;
  licensePlate: string | null;
  driverName: string | null;
  driverRating: number | null;
  pickupLat: number | null;
  pickupLng: number | null;
  dropLat: number | null;
  dropLng: number | null;
}

function readOptionalString(value: unknown): string | null {
  if (typeof value !== "string") {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

function readOptionalNumber(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value === "string" && value.trim().length > 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

export function extractRideMetadata(
  metadata?: Record<string, unknown> | null
): RideMetadataInfo {
  const m = metadata ?? {};
  return {
    vehicleType: readOptionalString(m.vehicle_type),
    pickup: readOptionalString(m.pickup),
    drop: readOptionalString(m.drop),
    pickupTime: readOptionalString(m.pickup_time),
    dropTime: readOptionalString(m.drop_time),
    distanceKm: readOptionalNumber(m.distance_km),
    durationMinutes: readOptionalNumber(m.duration_minutes),
    licensePlate: readOptionalString(m.license_plate),
    driverName: readOptionalString(m.driver_name),
    driverRating: readOptionalNumber(m.driver_rating),
    pickupLat: readOptionalNumber(m.pickup_lat),
    pickupLng: readOptionalNumber(m.pickup_lng),
    dropLat: readOptionalNumber(m.drop_lat),
    dropLng: readOptionalNumber(m.drop_lng),
  };
}

export function formatDurationMinutes(minutes: number | null | undefined): string {
  if (typeof minutes !== "number" || !Number.isFinite(minutes) || minutes <= 0) {
    return "";
  }
  const rounded = Math.round(minutes);
  const hrs = Math.floor(rounded / 60);
  const mins = rounded % 60;
  if (hrs === 0) {
    return `${mins} min`;
  }
  if (mins === 0) {
    return `${hrs} hr`;
  }
  return `${hrs}h ${mins}m`;
}

export function getGoogleMapsLocationUrl(
  address?: string | null,
  lat?: number | null,
  lng?: number | null
): string | null {
  if (
    typeof lat === "number" &&
    Number.isFinite(lat) &&
    typeof lng === "number" &&
    Number.isFinite(lng)
  ) {
    return `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
  }
  if (address && address.trim().length > 0) {
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(address.trim())}`;
  }
  return null;
}

export function getGoogleMapsRouteUrl(options: {
  pickup?: string | null;
  drop?: string | null;
  pickupLat?: number | null;
  pickupLng?: number | null;
  dropLat?: number | null;
  dropLng?: number | null;
}): string | null {
  const origin =
    typeof options.pickupLat === "number" &&
    Number.isFinite(options.pickupLat) &&
    typeof options.pickupLng === "number" &&
    Number.isFinite(options.pickupLng)
      ? `${options.pickupLat},${options.pickupLng}`
      : options.pickup?.trim() || "";
  const destination =
    typeof options.dropLat === "number" &&
    Number.isFinite(options.dropLat) &&
    typeof options.dropLng === "number" &&
    Number.isFinite(options.dropLng)
      ? `${options.dropLat},${options.dropLng}`
      : options.drop?.trim() || "";

  if (!origin || !destination) {
    return null;
  }
  return `https://www.google.com/maps/dir/?api=1&origin=${encodeURIComponent(origin)}&destination=${encodeURIComponent(destination)}&travelmode=driving`;
}

export interface EventMetadataInfo {
  eventName: string | null;
  eventType: string | null;
  venue: string | null;
  screen: string | null;
  seats: string | null;
  eventDate: string | null;
  ticketCount: number | null;
  bookingId: string | null;
  districtOrderId: string | null;
  bundleEmails: number | null;
  bundlePdfs: number | null;
}

export function extractEventMetadata(
  metadata?: Record<string, unknown> | null
): EventMetadataInfo {
  const m = metadata ?? {};
  return {
    eventName: readOptionalString(m.event_name),
    eventType: readOptionalString(m.event_type)?.toLowerCase() ?? null,
    venue: readOptionalString(m.venue),
    screen: readOptionalString(m.screen),
    seats: readOptionalString(m.seats),
    eventDate: readOptionalString(m.event_date),
    ticketCount: readOptionalNumber(m.ticket_count),
    bookingId: readOptionalString(m.booking_id),
    districtOrderId: readOptionalString(m.district_order_id),
    bundleEmails: readOptionalNumber(m.district_bundle_emails),
    bundlePdfs: readOptionalNumber(m.district_bundle_pdfs),
  };
}

export function formatEventTypeLabel(
  eventType: string | null | undefined
): string {
  const normalized = (eventType ?? "events").trim().toLowerCase();
  switch (normalized) {
    case "movies":
      return "Movies";
    case "concerts":
      return "Concerts";
    case "dining":
      return "Dining";
    case "comedy":
      return "Comedy";
    case "sports":
      return "Sports";
    case "events":
    case "":
      return "Events";
    default:
      return normalized.charAt(0).toUpperCase() + normalized.slice(1);
  }
}
