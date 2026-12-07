"use client";

import { AlertTriangle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { getApiErrorMessage } from "@/lib/api";
import type { HealthStatus } from "@/types";

interface BackendStatusBannerProps {
  health?: HealthStatus;
  healthError?: unknown;
  apiError?: unknown;
  fallbackMessage?: string;
  onRetry: () => void;
}

export function BackendStatusBanner({
  health,
  healthError,
  apiError,
  fallbackMessage = "Start MongoDB and FastAPI to view live spending analytics.",
  onRetry,
}: BackendStatusBannerProps) {
  const isDegraded =
    Boolean(healthError) ||
    (Boolean(health) && health?.db !== "connected") ||
    Boolean(apiError);

  if (!isDegraded) {
    return null;
  }

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
        <div>
          <p className="font-medium">
            {healthError
              ? "FastAPI backend is unreachable"
              : "MongoDB connection is currently degraded"}
          </p>
          <p className="mt-0.5 text-xs opacity-90">
            {apiError
              ? getApiErrorMessage(apiError, fallbackMessage)
              : "Start your MongoDB service and FastAPI backend, then retry."}
          </p>
        </div>
      </div>
      <Button type="button" variant="outline" size="sm" onClick={onRetry}>
        Retry Connection
      </Button>
    </div>
  );
}
