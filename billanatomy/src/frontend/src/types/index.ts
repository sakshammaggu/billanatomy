export type Vertical =
  | "food"
  | "quick_commerce"
  | "rides"
  | "shopping"
  | "events"
  | "travel"
  | "subscriptions"
  | "other";

export type ServiceName =
  | "zomato"
  | "swiggy"
  | "blinkit"
  | "uber"
  | "rapido"
  | "district"
  | "bookmyshow"
  | "other";

export type ServiceStatus = "active" | "coming_soon";

export type DetailLevel = "totals_only" | "parsed_needs_check" | "full";

export type SourceType = "email" | "pdf" | "manual";

export interface BillItem {
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  category?: string | null;
}

export interface BillCharges {
  delivery_fee: number;
  platform_fee: number;
  handling_fee: number;
  small_cart_fee: number;
  packaging_fee: number;
  surge_fee: number;
  convenience_fee: number;
  shipping_fee: number;
  taxes: number;
  tip: number;
  other_charges: number;
}

export interface BillDiscounts {
  coupon_code?: string | null;
  coupon_discount: number;
  cashback: number;
  other_discount: number;
  total_discount: number;
}

export interface Bill {
  id: string;
  source_service: ServiceName | string;
  vertical: Vertical | string;
  order_ref?: string | null;
  merchant_name: string;
  canonical_merchant?: string | null;
  order_date: string;
  parsed_at: string;
  items: BillItem[];
  charges: BillCharges;
  discounts: BillDiscounts;
  total_paid: number;
  currency?: string;
  payment_method?: string | null;
  detail_level: DetailLevel;
  source_type: SourceType;
  source_email_id?: string | null;
  source_file_path?: string | null;
  raw_content_ref?: string | null;
  metadata?: Record<string, unknown>;
  user_rating?: number | null;
  user_notes?: string | null;
  user_tags: string[];
  is_reviewed: boolean;
  created_at: string;
  updated_at: string;
  parser_version?: string | null;
}

export interface SyncState {
  source: string;
  last_history_id?: string | null;
  last_synced_at?: string | null;
  status: "idle" | "syncing" | "error";
  total_emails_processed: number;
  last_error?: string | null;
}

export interface HealthStatus {
  status: "healthy" | "degraded";
  db: "connected" | "disconnected";
  version: string;
}

export interface AuthStatus {
  connected: boolean;
  email: string | null;
  last_synced: string | null;
  sync_status: "idle" | "syncing" | "error";
  needs_reauth: boolean;
  scopes: string[];
  connected_at: string | null;
  configured: boolean;
}

export interface GoogleAuthUrlResponse {
  auth_url: string;
  expires_in: number;
}

export interface AuthDisconnectResponse {
  disconnected: boolean;
  revoked: boolean;
  message: string;
}
