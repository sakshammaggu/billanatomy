import type { DetailLevel, ServiceName, ServiceStatus, Vertical } from "@/types";

export const APP_NAME = "BillAnatomy";
export const APP_TAGLINE = "Dissect every rupee you spend";

export interface VerticalMeta {
  id: Vertical;
  label: string;
  color: string;
  href: string;
}

export const VERTICAL_META: Record<Vertical, VerticalMeta> = {
  food: {
    id: "food",
    label: "Food",
    color: "#0D9488",
    href: "/food",
  },
  quick_commerce: {
    id: "quick_commerce",
    label: "Quick Commerce",
    color: "#2563EB",
    href: "/quick-commerce",
  },
  rides: {
    id: "rides",
    label: "Rides",
    color: "#B45309",
    href: "/rides",
  },
  shopping: {
    id: "shopping",
    label: "Shopping",
    color: "#EA580C",
    href: "/shopping",
  },
  events: {
    id: "events",
    label: "Events",
    color: "#7C3AED",
    href: "/events",
  },
  travel: {
    id: "travel",
    label: "Travel",
    color: "#4338CA",
    href: "/travel",
  },
  subscriptions: {
    id: "subscriptions",
    label: "Subscriptions",
    color: "#DB2777",
    href: "/subscriptions",
  },
  other: {
    id: "other",
    label: "Other",
    color: "#A3A3A3",
    href: "/other",
  },
};

export interface ServiceMeta {
  id: ServiceName;
  label: string;
  color: string;
  vertical: Vertical;
  status: ServiceStatus;
  rolloutWave: 1 | 2;
  href: string;
}

export const SERVICE_META: Record<ServiceName, ServiceMeta> = {
  zomato: {
    id: "zomato",
    label: "Zomato",
    color: "#E23744",
    vertical: "food",
    status: "active",
    rolloutWave: 1,
    href: "/food/zomato",
  },
  swiggy: {
    id: "swiggy",
    label: "Swiggy",
    color: "#FC8019",
    vertical: "food",
    status: "coming_soon",
    rolloutWave: 2,
    href: "/food/swiggy",
  },
  blinkit: {
    id: "blinkit",
    label: "Blinkit",
    color: "#F7D94E",
    vertical: "quick_commerce",
    status: "active",
    rolloutWave: 1,
    href: "/quick-commerce/blinkit",
  },
  uber: {
    id: "uber",
    label: "Uber",
    color: "#171717",
    vertical: "rides",
    status: "active",
    rolloutWave: 1,
    href: "/rides/uber",
  },
  rapido: {
    id: "rapido",
    label: "Rapido",
    color: "#FFD700",
    vertical: "rides",
    status: "coming_soon",
    rolloutWave: 2,
    href: "/rides/rapido",
  },
  district: {
    id: "district",
    label: "District",
    color: "#2563EB",
    vertical: "events",
    status: "active",
    rolloutWave: 1,
    href: "/events/district",
  },
  bookmyshow: {
    id: "bookmyshow",
    label: "BookMyShow",
    color: "#C0392B",
    vertical: "events",
    status: "coming_soon",
    rolloutWave: 2,
    href: "/events/bookmyshow",
  },
  other: {
    id: "other",
    label: "Other",
    color: "#A3A3A3",
    vertical: "other",
    status: "active",
    rolloutWave: 1,
    href: "/other",
  },
};

export function getServicesForVertical(vertical: Vertical): ServiceMeta[] {
  return Object.values(SERVICE_META).filter(
    (service) => service.vertical === vertical
  );
}

export function getActiveServicesForVertical(vertical: Vertical): ServiceMeta[] {
  return getServicesForVertical(vertical).filter(
    (service) => service.status === "active"
  );
}

export function getServiceMeta(serviceId: string): ServiceMeta | undefined {
  const key = serviceId.trim().toLowerCase() as ServiceName;
  return SERVICE_META[key];
}

export const FEE_TYPE_COLORS = {
  delivery: "#92400E",
  surge: "#C2410C",
  platform: "#B45309",
  convenience: "#9A3412",
  handling: "#78350F",
  shipping: "#A16207",
} as const;

export interface HiddenFeeMeta {
  key: string;
  label: string;
  shortLabel: string;
  color: string;
}

export const HIDDEN_FEE_META: Record<string, HiddenFeeMeta> = {
  delivery_fee: {
    key: "delivery_fee",
    label: "Delivery fee",
    shortLabel: "Delivery",
    color: FEE_TYPE_COLORS.delivery,
  },
  surge_fee: {
    key: "surge_fee",
    label: "Surge fee",
    shortLabel: "Surge",
    color: FEE_TYPE_COLORS.surge,
  },
  shipping_fee: {
    key: "shipping_fee",
    label: "Shipping fee",
    shortLabel: "Shipping",
    color: FEE_TYPE_COLORS.shipping,
  },
  convenience_fee: {
    key: "convenience_fee",
    label: "Convenience fee",
    shortLabel: "Convenience",
    color: FEE_TYPE_COLORS.convenience,
  },
  handling_fee: {
    key: "handling_fee",
    label: "Handling fee",
    shortLabel: "Handling",
    color: FEE_TYPE_COLORS.handling,
  },
  platform_fee: {
    key: "platform_fee",
    label: "Platform fee",
    shortLabel: "Platform",
    color: FEE_TYPE_COLORS.platform,
  },
  small_cart_fee: {
    key: "small_cart_fee",
    label: "Small-cart fee",
    shortLabel: "Small-cart",
    color: "#D97706",
  },
  packaging_fee: {
    key: "packaging_fee",
    label: "Packaging fee",
    shortLabel: "Packaging",
    color: "#B45309",
  },
  other_charges: {
    key: "other_charges",
    label: "Other charges",
    shortLabel: "Other",
    color: "#78716C",
  },
};

export function getHiddenFeeMeta(feeType: string): HiddenFeeMeta {
  const normalized = feeType.trim().toLowerCase();
  return (
    HIDDEN_FEE_META[normalized] ?? {
      key: normalized,
      label: feeType,
      shortLabel: feeType,
      color: "#92400E",
    }
  );
}

export const DETAIL_LEVEL_META: Record<
  DetailLevel,
  { label: string; className: string }
> = {
  full: {
    label: "Full",
    className: "bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-900",
  },
  totals_only: {
    label: "Totals only",
    className: "bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-900",
  },
  parsed_needs_check: {
    label: "Needs check",
    className: "bg-red-50 text-red-700 border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-900",
  },
};

export interface NavItem {
  label: string;
  href: string;
  icon:
    | "overview"
    | "food"
    | "rides"
    | "quick_commerce"
    | "events"
    | "travel"
    | "hidden_costs"
    | "insights"
    | "settings"
    | "status";
  section: "primary" | "analytics" | "system";
  vertical?: Vertical;
  readyInScaffold?: boolean;
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Overview", href: "/", icon: "overview", section: "primary", readyInScaffold: true },
  { label: "Food", href: "/food", icon: "food", section: "primary", vertical: "food", readyInScaffold: true },
  { label: "Rides", href: "/rides", icon: "rides", section: "primary", vertical: "rides", readyInScaffold: true },
  {
    label: "Quick Commerce",
    href: "/quick-commerce",
    icon: "quick_commerce",
    section: "primary",
    vertical: "quick_commerce",
    readyInScaffold: true,
  },
  {
    label: "Events",
    href: "/events",
    icon: "events",
    section: "primary",
    vertical: "events",
    readyInScaffold: true,
  },
  { label: "Travel", href: "/travel", icon: "travel", section: "primary", vertical: "travel" },
  { label: "Hidden Costs", href: "/hidden-costs", icon: "hidden_costs", section: "analytics", readyInScaffold: true },
  { label: "Insights", href: "/insights", icon: "insights", section: "analytics" },
  { label: "Settings", href: "/settings", icon: "settings", section: "system", readyInScaffold: true },
  { label: "System Status", href: "/status", icon: "status", section: "system", readyInScaffold: true },
];

export function isRouteReady(href: string): boolean {
  return NAV_ITEMS.some(
    (item) =>
      Boolean(item.readyInScaffold) &&
      (item.href === href || (item.href !== "/" && href.startsWith(`${item.href}/`)))
  );
}
