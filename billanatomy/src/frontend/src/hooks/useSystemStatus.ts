"use client";

import useSWR from "swr";

import { fetchSystemStatus } from "@/lib/api";
import type { SystemStatusResponse } from "@/types";

export const SYSTEM_STATUS_SWR_KEY = "api-system-status";

export function useSystemStatus() {
  return useSWR<SystemStatusResponse>(SYSTEM_STATUS_SWR_KEY, fetchSystemStatus, {
    refreshInterval: 30_000,
    revalidateOnFocus: true,
    shouldRetryOnError: false,
  });
}
