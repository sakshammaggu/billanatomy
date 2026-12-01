import axios, { type AxiosError } from "axios";

import type { HealthStatus } from "@/types";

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
