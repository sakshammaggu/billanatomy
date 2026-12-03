"use client";

import useSWR from "swr";

import { fetchSyncStatus } from "@/lib/api";
import type { SyncStatusOverview } from "@/types";

export const SYNC_STATUS_SWR_KEY = "api-sync-status";

interface UseSyncStatusOptions {
  onSuccess?: (data: SyncStatusOverview) => void;
}

export function useSyncStatus(options?: UseSyncStatusOptions) {
  return useSWR<SyncStatusOverview>(SYNC_STATUS_SWR_KEY, fetchSyncStatus, {
    revalidateOnFocus: true,
    shouldRetryOnError: false,
    refreshInterval: (latestData) => (latestData?.is_syncing ? 1500 : 0),
    onSuccess: options?.onSuccess,
  });
}
