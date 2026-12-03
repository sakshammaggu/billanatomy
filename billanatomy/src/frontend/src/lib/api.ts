import axios, { type AxiosError } from "axios";

import type {
  AuthDisconnectResponse,
  AuthStatus,
  GoogleAuthUrlResponse,
  HealthStatus,
  ProcessedEmailListResponse,
  SyncStatusOverview,
  SyncTriggerRequest,
  SyncTriggerResponse,
  SystemStatusResponse,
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
