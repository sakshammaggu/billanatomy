import { format, formatDistanceToNow, isValid, parseISO } from "date-fns";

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
