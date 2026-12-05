"use client";

import useSWR from "swr";

import { fetchBillById, fetchBills, fetchOverviewStats } from "@/lib/api";
import type {
  AggregationResponse,
  Bill,
  BillFiltersParams,
  BillListResponse,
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
      revalidateOnFocus: false,
      shouldRetryOnError: false,
    }
  );
}

export function useOverviewStats(
  params?: Omit<BillFiltersParams, "sort_by" | "sort_desc" | "page" | "limit">
) {
  const serializedParams = params ? JSON.stringify(params) : "";
  return useSWR<AggregationResponse>(
    [`${BILLS_SWR_PREFIX}-overview`, serializedParams],
    () => fetchOverviewStats(params),
    {
      revalidateOnFocus: true,
      shouldRetryOnError: false,
    }
  );
}
