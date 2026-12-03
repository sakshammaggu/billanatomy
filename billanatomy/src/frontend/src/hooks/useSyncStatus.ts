"use client";

import useSWR from "swr";

import { fetchSyncStatus } from "@/lib/api";
import type { SyncStatusOverview } from "@/types";

export const SYNC_STATUS_SWR_KEY = "api-sync-status";

export function useSyncStatus() {
  return useSWR<SyncStatusOverview>(SYNC_STATUS_SWR_KEY, fetchSyncStatus, {
    revalidateOnFocus: true,
    shouldRetryOnError: false,
  });
}
