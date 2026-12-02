"use client";

import useSWR from "swr";

import { fetchAuthStatus } from "@/lib/api";
import type { AuthStatus } from "@/types";

export const AUTH_STATUS_SWR_KEY = "api-auth-status";

export function useAuthStatus() {
  return useSWR<AuthStatus>(AUTH_STATUS_SWR_KEY, fetchAuthStatus, {
    revalidateOnFocus: true,
    shouldRetryOnError: false,
  });
}
