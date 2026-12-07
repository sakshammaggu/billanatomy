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
