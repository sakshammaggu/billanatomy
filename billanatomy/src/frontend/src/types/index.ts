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

export interface BillSourcePDF {
  sha256: string;
  filename: string;
  label: string;
  original_filename?: string | null;
  size_bytes: number;
  source_kind: "attachment" | "email_link" | "upload";
  source_url?: string | null;
  is_primary: boolean;
}

export interface Bill {
  id: string;
  source_service: ServiceName | string;
  vertical: Vertical | string;
  order_ref?: string | null;
  merchant_name: string;
  canonical_merchant?: string | null;
  order_date: string;
  order_date_has_time?: boolean;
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
  source_pdfs?: BillSourcePDF[];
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
  id?: string;
  source: string;
  account_email?: string | null;
  last_history_id?: string | null;
  last_synced_at?: string | null;
  status: "idle" | "syncing" | "error";
  total_emails_processed: number;
  current_run_total?: number;
  current_run_processed?: number;
  current_run_failed?: number;
  current_run_skipped?: number;
  last_error?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface EmailAttachmentMeta {
  attachment_id?: string | null;
  filename: string;
  mime_type: string;
  size_bytes: number;
  is_pdf: boolean;
  sha256?: string | null;
}

export interface ProcessedEmailRecord {
  id: string;
  gmail_message_id: string;
  thread_id?: string | null;
  history_id?: string | null;
  sender: string;
  subject: string;
  received_at: string;
  status: "processed" | "failed" | "skipped" | "pending";
  service_detected?: string | null;
  bill_id?: string | null;
  has_pdf_attachment: boolean;
  attachments: EmailAttachmentMeta[];
  invoice_link_url?: string | null;
  fetched_pdf_sha256?: string | null;
  has_html: boolean;
  has_text: boolean;
  error?: string | null;
  raw_snippet?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProcessedEmailListResponse {
  items: ProcessedEmailRecord[];
  total: number;
  page: number;
  limit: number;
  has_more: boolean;
}

export interface ProcessedEmailCounts {
  total: number;
  processed: number;
  pending: number;
  failed: number;
  skipped: number;
  with_pdf: number;
}

export interface SyncTriggerRequest {
  max_results?: number;
  days_back?: number;
  query?: string;
  force_full_backfill?: boolean;
  retry_failed?: boolean;
  upgrade_incomplete?: boolean;
  background?: boolean;
}

export interface SyncRunSummary {
  mode: "initial" | "incremental" | "fallback_backfill" | "background";
  total: number;
  processed: number;
  failed: number;
  skipped: number;
  pending_parse: number;
  bills_created: number;
  bills_upgraded: number;
  already_synced_skipped: number;
  last_history_id?: string | null;
  started_at: string;
  completed_at?: string | null;
}

export interface SyncTriggerResponse {
  started: boolean;
  message: string;
  summary: SyncRunSummary;
  sync_state: SyncState;
}

export interface SyncStatusOverview {
  gmail_connected: boolean;
  needs_reauth: boolean;
  account_email: string | null;
  is_syncing: boolean;
  active_services: string[];
  known_senders_count: number;
  sync_state: SyncState | null;
  email_counts: ProcessedEmailCounts;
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

export type InfraHealthState =
  | "operational"
  | "partial"
  | "degraded"
  | "unavailable"
  | "unconfigured";

export type ServiceOperationalState =
  | "operational"
  | "awaiting_sync"
  | "awaiting_parser"
  | "coming_soon"
  | "degraded";

export type VerticalOperationalState =
  | "operational"
  | "catalog_ready"
  | "planned"
  | "degraded";

export type FeatureOperationalState =
  | "live"
  | "partial"
  | "planned"
  | "degraded";

export interface InfrastructureComponentStatus {
  id: string;
  name: string;
  status: InfraHealthState;
  summary: string;
  details: Record<string, unknown>;
}

export interface DatabaseCollectionStats {
  bills: number | null;
  reviewed_bills: number | null;
  processed_emails: number | null;
  merchants: number | null;
  sync_states: number | null;
  oauth_credentials: number | null;
  oauth_states: number | null;
}

export interface DetailLevelStatus {
  id: DetailLevel;
  label: string;
  bill_count: number | null;
}

export interface ServiceLiveStatus {
  id: string;
  label: string;
  vertical: string;
  vertical_label: string;
  color: string;
  href: string;
  rollout_wave: number;
  rollout_status: ServiceStatus;
  parser_ready: boolean;
  sync_ready: boolean;
  known_senders_count: number;
  bill_count: number | null;
  total_spend: number | null;
  processed_email_count: number | null;
  last_bill_at: string | null;
  operational_status: ServiceOperationalState;
  status_reason: string;
}

export interface VerticalLiveStatus {
  id: string;
  label: string;
  color: string;
  href: string;
  target_pr: string;
  operational_status: VerticalOperationalState;
  status_reason: string;
  active_services: string[];
  upcoming_services: string[];
  parsers_ready: number;
  total_catalog_services: number;
  api_ready: boolean;
  bill_count: number | null;
  total_spend: number | null;
  last_bill_at: string | null;
}

export interface FeatureLiveStatus {
  id: string;
  name: string;
  category: "core" | "ingestion" | "verticals" | "analytics" | "experience";
  status: FeatureOperationalState;
  target_pr: string;
  summary: string;
  checks: string[];
  href: string | null;
}

export interface StatusSummaryCounts {
  verticals_total: number;
  verticals_with_active_catalog: number;
  verticals_with_data: number;
  services_total: number;
  services_active_wave: number;
  services_coming_soon: number;
  services_parsers_ready: number;
  features_total: number;
  features_live: number;
  features_partial: number;
  features_planned: number;
}

export interface SystemStatusResponse {
  overall_status: "healthy" | "degraded";
  checked_at: string;
  app_name: string;
  version: string;
  environment: string;
  uptime_seconds: number;
  summary: StatusSummaryCounts;
  infrastructure: InfrastructureComponentStatus[];
  database_collections: DatabaseCollectionStats;
  detail_levels: DetailLevelStatus[];
  verticals: VerticalLiveStatus[];
  services: ServiceLiveStatus[];
  features: FeatureLiveStatus[];
}

export interface BillSummary {
  id: string;
  source_service: ServiceName | string;
  vertical: Vertical | string;
  order_ref?: string | null;
  merchant_name: string;
  canonical_merchant?: string | null;
  order_date: string;
  order_date_has_time?: boolean;
  total_paid: number;
  currency: string;
  hidden_fees_total: number;
  small_cart_fee?: number;
  handling_fee?: number;
  convenience_fee?: number;
  taxes?: number;
  total_discount: number;
  items_count: number;
  items_preview?: string[];
  detail_level: DetailLevel;
  source_type: SourceType | string;
  metadata?: Record<string, unknown>;
  user_rating?: number | null;
  user_tags: string[];
  is_reviewed: boolean;
}

export interface BillListResponse {
  items: BillSummary[];
  total: number;
  page: number;
  limit: number;
  has_more: boolean;
}

export interface BillDeleteResponse {
  deleted: boolean;
  id: string;
  message: string;
}

export interface BillFiltersParams {
  service?: string;
  vertical?: string;
  date_from?: string;
  date_to?: string;
  merchant?: string;
  min_amount?: number;
  max_amount?: number;
  detail_level?: DetailLevel | string;
  is_reviewed?: boolean;
  tag?: string;
  min_rating?: number;
  source_type?: SourceType;
  vehicle_type?: string;
  pickup?: string;
  drop?: string;
  has_surge?: boolean;
  has_small_cart?: boolean;
  fee_type?: string;
  event_type?: string;
  venue?: string;
  search?: string;
  sort_by?: "order_date" | "total_paid" | "created_at" | "user_rating";
  sort_desc?: boolean;
  page?: number;
  limit?: number;
}

export interface BillUpdatePayload {
  vertical?: string;
  order_ref?: string | null;
  merchant_name?: string;
  canonical_merchant?: string | null;
  order_date?: string;
  items?: BillItem[];
  charges?: BillCharges;
  discounts?: BillDiscounts;
  total_paid?: number;
  currency?: string;
  payment_method?: string | null;
  detail_level?: DetailLevel;
  metadata?: Record<string, unknown>;
  user_rating?: number | null;
  user_notes?: string | null;
  user_tags?: string[];
  is_reviewed?: boolean;
}

export interface PDFUploadResponse {
  saved: boolean;
  deduplicated: boolean;
  upgraded: boolean;
  detected_service: string;
  vertical: string;
  filename: string;
  sha256: string;
  page_count: number;
  extraction_method: string;
  warnings: string[];
  message: string;
  bill?: Bill | null;
  preview?: Omit<Bill, "id" | "created_at" | "updated_at"> | null;
}

export interface VerticalSpendBucket {
  vertical: string;
  total_spend: number;
  total_fees: number;
  bill_count: number;
  share_pct: number;
}

export interface ServiceSpendBucket {
  service: string;
  vertical: string;
  total_spend: number;
  total_fees: number;
  total_discounts: number;
  bill_count: number;
}

export interface FeeBreakdownItem {
  fee_type: string;
  label: string;
  amount: number;
  share_pct: number;
  bill_count?: number;
}

export interface DetailCoverageSummary {
  full_count: number;
  totals_only_count: number;
  needs_check_count: number;
  total_count: number;
  full_coverage_pct: number;
}

export interface AggregationResponse {
  total_spend: number;
  total_hidden_fees: number;
  total_taxes: number;
  total_tips: number;
  total_discounts: number;
  net_fee_impact: number;
  bill_count: number;
  avg_order_value: number;
  detail_coverage: DetailCoverageSummary;
  by_vertical: VerticalSpendBucket[];
  by_service: ServiceSpendBucket[];
  by_fee_type: FeeBreakdownItem[];
}

export interface DiscountRealitySummary {
  total_discounts: number;
  coupon_discounts: number;
  cashback: number;
  other_discounts: number;
  total_hidden_fees: number;
  net_impact: number;
  fees_exceeded_discounts: boolean;
}

export interface ServiceFeeBreakdown {
  service: string;
  vertical: string;
  total_spend: number;
  total_fees: number;
  fee_pct_of_spend: number;
  total_discounts: number;
  net_impact: number;
  bill_count: number;
  avg_fee_per_order: number;
}

export interface FeeOffenderBill {
  bill_id: string;
  source_service: string;
  vertical: string;
  merchant_name: string;
  canonical_merchant?: string | null;
  order_date: string;
  order_date_has_time?: boolean;
  total_paid: number;
  hidden_fees_total: number;
  fee_pct: number;
  top_fee_type?: string | null;
  top_fee_amount: number;
}

export interface FeeTrendPoint {
  period: string;
  total_spend: number;
  total_hidden_fees: number;
  total_discounts: number;
  net_impact: number;
  fee_pct_of_spend: number;
  bill_count: number;
}

export interface FeeStatsResponse {
  total_spend: number;
  total_hidden_fees: number;
  total_taxes: number;
  total_tips: number;
  hidden_fees_pct_of_spend: number;
  bill_count: number;
  bills_with_fees_count: number;
  offender_threshold_pct: number;
  offenders_total_count?: number;
  by_fee_type: FeeBreakdownItem[];
  by_service: ServiceFeeBreakdown[];
  discount_reality: DiscountRealitySummary;
  biggest_offenders: FeeOffenderBill[];
  monthly_trend: FeeTrendPoint[];
}

export interface TimelineBucket {
  period: string;
  period_start: string;
  total_spend: number;
  total_hidden_fees: number;
  total_taxes: number;
  total_discounts: number;
  bill_count: number;
  avg_order_value: number;
  by_vertical: Record<string, number>;
  by_service: Record<string, number>;
}

export interface TimelineStatsResponse {
  granularity: "day" | "week" | "month";
  points: TimelineBucket[];
  total_spend: number;
  total_hidden_fees: number;
  total_bills: number;
}

export interface MerchantStatItem {
  merchant: string;
  raw_names: string[];
  services: string[];
  verticals: string[];
  order_count: number;
  total_spend: number;
  total_hidden_fees: number;
  total_discounts: number;
  avg_order_value: number;
  avg_rating?: number | null;
  rated_count: number;
  last_order_date: string;
  first_order_date: string;
}

export interface MerchantStatsResponse {
  merchants: MerchantStatItem[];
  total_merchants: number;
  total_spend: number;
  total_orders: number;
}

export interface CostSplitItem {
  component: string;
  label: string;
  amount: number;
  share_pct: number;
}

export interface TopItemStat {
  name: string;
  total_quantity: number;
  order_count: number;
  total_spend: number;
  avg_unit_price: number;
}

export interface FoodVerticalMetrics {
  top_restaurants: MerchantStatItem[];
  top_dishes: TopItemStat[];
  coupon_usage_count: number;
  coupon_usage_pct: number;
  avg_delivery_fee: number;
  avg_fee_per_order: number;
}

export interface HourlyRideStat {
  hour: number;
  ride_count: number;
  total_spend: number;
  total_distance_km: number;
  avg_cost_per_km?: number | null;
  avg_fare: number;
  surge_total: number;
}

export interface FrequentRouteStat {
  pickup: string;
  drop: string;
  route_label: string;
  ride_count: number;
  total_spend: number;
  avg_fare: number;
  avg_distance_km?: number | null;
  surge_total: number;
  pickup_lat?: number | null;
  pickup_lng?: number | null;
  drop_lat?: number | null;
  drop_lng?: number | null;
}

export interface VehicleTypeStat {
  vehicle_type: string;
  ride_count: number;
  total_spend: number;
  avg_fare: number;
  total_distance_km: number;
}

export interface RidesVerticalMetrics {
  total_distance_km: number;
  rides_with_distance_count: number;
  total_duration_minutes: number;
  avg_cost_per_km?: number | null;
  avg_distance_km?: number | null;
  total_surge_fee: number;
  surge_rides_count: number;
  surge_rides_pct: number;
  cost_per_km_by_hour: HourlyRideStat[];
  frequent_routes: FrequentRouteStat[];
  vehicle_breakdown: VehicleTypeStat[];
}

export interface BasketHistogramBucket {
  label: string;
  min_amount: number;
  max_amount?: number | null;
  order_count: number;
  total_spend: number;
}

export interface QuickCommerceVerticalMetrics {
  orders_per_week: number;
  avg_basket_size: number;
  avg_items_per_order: number;
  small_cart_orders_count: number;
  small_cart_orders_pct: number;
  total_small_cart_fees: number;
  avg_small_cart_fee: number;
  small_cart_avg_basket: number;
  total_handling_fees: number;
  total_delivery_fees: number;
  total_surge_fees: number;
  avg_fee_per_order: number;
  total_mrp_savings: number;
  most_bought_items: TopItemStat[];
  basket_histogram: BasketHistogramBucket[];
}

export interface EventTypeStat {
  event_type: string;
  booking_count: number;
  ticket_count: number;
  total_spend: number;
  convenience_fees: number;
  share_pct: number;
}

export interface VenueStat {
  venue: string;
  booking_count: number;
  ticket_count: number;
  total_spend: number;
  convenience_fees: number;
}

export interface EventBookingFeeItem {
  bill_id: string;
  merchant_name: string;
  event_type: string;
  venue?: string | null;
  order_date: string;
  order_date_has_time?: boolean;
  ticket_count: number;
  total_paid: number;
  convenience_fee: number;
  taxes: number;
  fee_pct: number;
}

export interface EventsVerticalMetrics {
  total_bookings: number;
  total_tickets: number;
  total_convenience_fees: number;
  avg_convenience_fee: number;
  convenience_fee_pct_of_spend: number;
  bookings_with_conv_fee_count: number;
  max_convenience_fee: number;
  total_fnb_spend: number;
  bookings_with_fnb_count: number;
  spend_by_type: EventTypeStat[];
  top_venues: VenueStat[];
  booking_fee_breakdown: EventBookingFeeItem[];
}

export interface VerticalStatsResponse {
  vertical: string;
  vertical_label: string;
  service_scope?: string | null;
  total_spend: number;
  total_hidden_fees: number;
  total_taxes: number;
  total_tips: number;
  total_discounts: number;
  net_fee_impact: number;
  bill_count: number;
  avg_order_value: number;
  fees_pct_of_spend: number;
  detail_coverage: DetailCoverageSummary;
  by_service: ServiceSpendBucket[];
  cost_split: CostSplitItem[];
  top_merchants: MerchantStatItem[];
  top_items: TopItemStat[];
  food_insights?: FoodVerticalMetrics | null;
  rides_insights?: RidesVerticalMetrics | null;
  quick_commerce_insights?: QuickCommerceVerticalMetrics | null;
  events_insights?: EventsVerticalMetrics | null;
}
