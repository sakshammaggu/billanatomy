import axios, { type AxiosError } from "axios";

import type {
  AggregationResponse,
  AuthDisconnectResponse,
  AuthStatus,
  Bill,
  BillDeleteResponse,
  BillFiltersParams,
  BillListResponse,
  BillUpdatePayload,
  FeeStatsResponse,
  GoogleAuthUrlResponse,
  HealthStatus,
  MerchantStatsResponse,
  PDFUploadResponse,
  ProcessedEmailListResponse,
  SyncStatusOverview,
  SyncTriggerRequest,
  SyncTriggerResponse,
  SystemStatusResponse,
  TimelineStatsResponse,
  VerticalStatsResponse,
} from "@/types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 15_000,
  headers: {
    "Content-Type": "application/json",
  },
});

export async function fetcher<T>(url: string): Promise<T> {
  const response = await apiClient.get<T>(url);
  return response.data;
}

/**
 * Extract a human-readable error message from an Axios or unknown error.
 */
export function getApiErrorMessage(err: unknown, fallback: string): string {
  if (axios.isAxiosError(err)) {
    const detail = (err.response?.data as { detail?: unknown } | undefined)?.detail;
    if (typeof detail === "string" && detail.trim().length > 0) {
      return detail;
    }
    if (
      err.code === "ECONNABORTED" ||
      err.message.toLowerCase().includes("timeout")
    ) {
      return "Request timed out while waiting for the server. Sync may still be running in the background.";
    }
    if (err.code === "ERR_NETWORK" || !err.response) {
      return "Unable to reach the FastAPI backend. Ensure the API server is running.";
    }
  }
  if (err instanceof Error && err.message.trim().length > 0) {
    return err.message;
  }
  return fallback;
}

/**
 * Fetch backend and MongoDB health status, preserving degraded 503 payloads.
 */
export async function fetchHealth(): Promise<HealthStatus> {
  try {
    const response = await apiClient.get<HealthStatus>("/api/health");
    return response.data;
  } catch (err) {
    const axiosErr = err as AxiosError<HealthStatus>;
    if (axiosErr.response?.data && "status" in axiosErr.response.data) {
      return axiosErr.response.data;
    }
    throw err;
  }
}

/**
 * Fetch current Gmail OAuth connection status and last sync timestamp.
 */
export async function fetchAuthStatus(): Promise<AuthStatus> {
  const response = await apiClient.get<AuthStatus>("/api/auth/status");
  return response.data;
}

/**
 * Request a Google OAuth2 authorization URL with CSRF state and PKCE challenge.
 */
export async function fetchGoogleAuthUrl(): Promise<GoogleAuthUrlResponse> {
  const response = await apiClient.get<GoogleAuthUrlResponse>("/api/auth/google/url");
  return response.data;
}

/**
 * Exchange an OAuth authorization code and CSRF state via the backend JSON API.
 */
export async function exchangeGoogleAuthCode(
  code: string,
  state: string
): Promise<AuthStatus> {
  const response = await apiClient.post<AuthStatus>("/api/auth/google/exchange", {
    code,
    state,
  });
  return response.data;
}

/**
 * Revoke and disconnect the active Gmail OAuth connection.
 */
export async function disconnectGmail(): Promise<AuthDisconnectResponse> {
  const response = await apiClient.post<AuthDisconnectResponse>(
    "/api/auth/disconnect"
  );
  return response.data;
}

/**
 * Fetch live dynamic status across infrastructure, verticals, services, parsers, and features.
 */
export async function fetchSystemStatus(): Promise<SystemStatusResponse> {
  const response = await apiClient.get<SystemStatusResponse>("/api/status");
  return response.data;
}

/**
 * Fetch current Gmail sync state, active sender count, and processed email counts.
 */
export async function fetchSyncStatus(): Promise<SyncStatusOverview> {
  const response = await apiClient.get<SyncStatusOverview>("/api/sync/status");
  return response.data;
}

/**
 * Trigger a manual Gmail backfill or incremental sync run.
 */
export async function triggerGmailSync(
  payload: SyncTriggerRequest = {}
): Promise<SyncTriggerResponse> {
  const response = await apiClient.post<SyncTriggerResponse>(
    "/api/sync/trigger",
    payload,
    { timeout: 60_000 }
  );
  return response.data;
}

/**
 * Fetch paginated Gmail messages recorded in the sync ledger.
 */
export async function fetchProcessedEmails(params?: {
  status?: "processed" | "failed" | "skipped" | "pending";
  service?: string;
  has_pdf?: boolean;
  page?: number;
  limit?: number;
}): Promise<ProcessedEmailListResponse> {
  const response = await apiClient.get<ProcessedEmailListResponse>(
    "/api/sync/emails",
    { params }
  );
  return response.data;
}

/**
 * Fetch paginated bills matching optional service, vertical, date, amount, and search filters.
 */
export async function fetchBills(
  params?: BillFiltersParams
): Promise<BillListResponse> {
  const response = await apiClient.get<BillListResponse>("/api/bills", {
    params,
  });
  return response.data;
}

/**
 * Fetch complete line items, charges, discounts, metadata, and review state for a single bill.
 */
export async function fetchBillById(billId: string): Promise<Bill> {
  const response = await apiClient.get<Bill>(
    `/api/bills/${encodeURIComponent(billId)}`
  );
  return response.data;
}

/**
 * Build the backend API URL to view or download a DB-stored PDF attached to a bill.
 */
export function getBillPdfUrl(billId: string, sha256: string): string {
  return `${API_BASE_URL}/api/bills/${encodeURIComponent(billId)}/pdfs/${encodeURIComponent(sha256)}`;
}

/**
 * Update a bill's editable fields, user rating, notes, tags, or review status.
 */
export async function updateBill(
  billId: string,
  payload: BillUpdatePayload
): Promise<Bill> {
  const response = await apiClient.patch<Bill>(
    `/api/bills/${encodeURIComponent(billId)}`,
    payload
  );
  return response.data;
}

/**
 * Delete a single bill document by ID.
 */
export async function deleteBill(billId: string): Promise<BillDeleteResponse> {
  const response = await apiClient.delete<BillDeleteResponse>(
    `/api/bills/${encodeURIComponent(billId)}`
  );
  return response.data;
}

/**
 * Upload and parse a PDF invoice or receipt into a Bill (or preview without saving).
 */
export async function uploadBillPdf(
  file: File,
  options?: { service?: string; save?: boolean }
): Promise<PDFUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);
  const response = await apiClient.post<PDFUploadResponse>(
    "/api/bills/upload-pdf",
    formData,
    {
      params: options,
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 30_000,
    }
  );
  return response.data;
}

/**
 * Fetch cross-vertical spending and hidden-fee overview KPIs.
 */
export async function fetchOverviewStats(
  params?: Omit<BillFiltersParams, "sort_by" | "sort_desc" | "page" | "limit">
): Promise<AggregationResponse> {
  const response = await apiClient.get<AggregationResponse>(
    "/api/bills/stats/overview",
    { params }
  );
  return response.data;
}

export interface FeeStatsQueryParams
  extends Omit<BillFiltersParams, "sort_by" | "sort_desc" | "page" | "limit"> {
  offender_threshold_pct?: number;
  offenders_limit?: number;
  tz_offset_minutes?: number;
}

/**
 * Fetch cross-app hidden-fee breakdown, discount reality check, and biggest offenders.
 */
export async function fetchFeeStats(
  params?: FeeStatsQueryParams
): Promise<FeeStatsResponse> {
  const response = await apiClient.get<FeeStatsResponse>(
    "/api/bills/stats/fees",
    { params }
  );
  return response.data;
}

export interface TimelineStatsQueryParams
  extends Omit<BillFiltersParams, "sort_by" | "sort_desc" | "page" | "limit"> {
  granularity?: "day" | "week" | "month";
  tz_offset_minutes?: number;
}

/**
 * Fetch chronological spending and hidden-fee totals grouped by day, week, or month.
 */
export async function fetchTimelineStats(
  params?: TimelineStatsQueryParams
): Promise<TimelineStatsResponse> {
  const response = await apiClient.get<TimelineStatsResponse>(
    "/api/bills/stats/timeline",
    { params }
  );
  return response.data;
}

export interface MerchantStatsQueryParams
  extends Omit<BillFiltersParams, "sort_by" | "sort_desc" | "page" | "limit"> {
  limit?: number;
  sort_by?:
    | "total_spend"
    | "order_count"
    | "avg_order_value"
    | "last_order_date"
    | "avg_rating";
}

/**
 * Fetch top canonical merchants ranked by spend, orders, AOV, or rating.
 */
export async function fetchMerchantStats(
  params?: MerchantStatsQueryParams
): Promise<MerchantStatsResponse> {
  const response = await apiClient.get<MerchantStatsResponse>(
    "/api/bills/stats/merchants",
    { params }
  );
  return response.data;
}

export interface VerticalStatsQueryParams
  extends Omit<
    BillFiltersParams,
    "vertical" | "sort_by" | "sort_desc" | "page" | "limit"
  > {
  merchants_limit?: number;
  items_limit?: number;
  tz_offset_minutes?: number;
}

/**
 * Fetch vertical-specific KPIs, cost split, top merchants, top items, and domain insights.
 */
export async function fetchVerticalStats(
  vertical: string,
  params?: VerticalStatsQueryParams
): Promise<VerticalStatsResponse> {
  const response = await apiClient.get<VerticalStatsResponse>(
    `/api/bills/stats/${encodeURIComponent(vertical)}`,
    { params }
  );
  return response.data;
}
