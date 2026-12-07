"use client";

import useSWR from "swr";

import {
  fetchBillById,
  fetchBills,
  fetchFeeStats,
  fetchMerchantStats,
  fetchOverviewStats,
  fetchTimelineStats,
  fetchVerticalStats,
  type FeeStatsQueryParams,
  type MerchantStatsQueryParams,
  type TimelineStatsQueryParams,
  type VerticalStatsQueryParams,
} from "@/lib/api";
import type {
  AggregationResponse,
  Bill,
  BillFiltersParams,
  BillListResponse,
  FeeStatsResponse,
  MerchantStatsResponse,
  TimelineStatsResponse,
  VerticalStatsResponse,
} from "@/types";

export const BILLS_SWR_PREFIX = "api-bills";

export function isBillsCacheKey(key: unknown): boolean {
  return (
    (typeof key === "string" && key.startsWith(BILLS_SWR_PREFIX)) ||
    (Array.isArray(key) &&
      typeof key[0] === "string" &&
      key[0].startsWith(BILLS_SWR_PREFIX))
  );
}

export function useBills(params?: BillFiltersParams) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<BillListResponse>(
    [`${BILLS_SWR_PREFIX}-list`, serializedParams],
    () => fetchBills(params),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}

export function useBillDetail(billId: string | null) {
  return useSWR<Bill>(
    billId ? `${BILLS_SWR_PREFIX}-detail:${billId}` : null,
    () => fetchBillById(billId as string),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}

export function useOverviewStats(
  params?: Omit<BillFiltersParams, "sort_by" | "sort_desc" | "page" | "limit"> | null
) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<AggregationResponse>(
    params === null ? null : [`${BILLS_SWR_PREFIX}-overview`, serializedParams],
    () => fetchOverviewStats(params ?? undefined),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}

export function useFeeStats(params?: FeeStatsQueryParams | null) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<FeeStatsResponse>(
    params === null ? null : [`${BILLS_SWR_PREFIX}-fees`, serializedParams],
    () => fetchFeeStats(params ?? undefined),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}

export function useTimelineStats(params?: TimelineStatsQueryParams | null) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<TimelineStatsResponse>(
    params === null ? null : [`${BILLS_SWR_PREFIX}-timeline`, serializedParams],
    () => fetchTimelineStats(params ?? undefined),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}

export function useMerchantStats(params?: MerchantStatsQueryParams | null) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<MerchantStatsResponse>(
    params === null ? null : [`${BILLS_SWR_PREFIX}-merchants`, serializedParams],
    () => fetchMerchantStats(params ?? undefined),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}

export function useVerticalStats(
  vertical: string | null,
  params?: VerticalStatsQueryParams | null
) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<VerticalStatsResponse>(
    !vertical || params === null
      ? null
      : [`${BILLS_SWR_PREFIX}-vertical-${vertical}`, serializedParams],
    () => fetchVerticalStats(vertical as string, params ?? undefined),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}
