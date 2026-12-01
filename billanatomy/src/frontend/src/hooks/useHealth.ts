"use client";

import useSWR from "swr";

import { fetchHealth } from "@/lib/api";
import type { HealthStatus } from "@/types";

export function useHealth() {
  return useSWR<HealthStatus>("api-health", fetchHealth, {
    refreshInterval: 30_000,
    revalidateOnFocus: true,
    shouldRetryOnError: false,
  });
}
