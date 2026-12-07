"use client";

import Link from "next/link";
import { Activity, ArrowRight, Database, Mail, Server } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatRelativeTime } from "@/lib/utils";
import type { AuthStatus, HealthStatus, SystemStatusResponse } from "@/types";

interface LiveSystemPulseProps {
  health?: HealthStatus;
  authStatus?: AuthStatus;
  systemStatus?: SystemStatusResponse;
  isHealthLoading?: boolean;
  isAuthLoading?: boolean;
  isStatusLoading?: boolean;
  healthError?: unknown;
}

export function LiveSystemPulse({
  health,
  authStatus,
  systemStatus,
  isHealthLoading = false,
  isAuthLoading = false,
  isStatusLoading = false,
  healthError,
}: LiveSystemPulseProps) {
  const dbHealthy = !healthError && health?.status === "healthy";

  return (
    <Card>
      <CardHeader className="flex flex-col gap-2 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2 text-base font-semibold">
            <Activity className="h-4 w-4 text-muted-foreground" />
            <span>Live System &amp; Capture Status</span>
          </CardTitle>
          <CardDescription>
            Real-time diagnostics from{" "}
            <code className="font-mono text-xs">GET /api/status</code> across
            infrastructure, Gmail OAuth, and active Wave 1 parsers
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="outline" size="xs" className="gap-1">
            <Link href="/settings">
              <span>Sources &amp; Sync</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </Button>
          <Button asChild variant="outline" size="xs" className="gap-1">
            <Link href="/status">
              <span>Full System Matrix</span>
              <ArrowRight className="h-3 w-3" />
            </Link>
          </Button>
        </div>
      </CardHeader>

      <CardContent>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Link
            href="/status"
            className="flex items-start gap-3 rounded-xl border border-border bg-background p-3.5 transition-colors hover:border-foreground/20 hover:bg-muted/30"
          >
            <Database className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-medium text-muted-foreground">
                  Backend &amp; DB
                </p>
                {!isHealthLoading && (
                  <Badge
                    variant="outline"
                    className={
                      dbHealthy
                        ? "h-4 border-emerald-200 bg-emerald-50 px-1.5 py-0 text-[10px] text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
                        : "h-4 border-red-200 bg-red-50 px-1.5 py-0 text-[10px] text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
                    }
                  >
                    {dbHealthy ? "Healthy" : healthError ? "Offline" : "Degraded"}
                  </Badge>
                )}
              </div>
              {isHealthLoading ? (
                <Skeleton className="mt-1.5 h-4 w-28" />
              ) : (
                <p className="mt-1 truncate text-xs font-semibold text-foreground">
                  {systemStatus?.database_collections.bills !== null &&
                  systemStatus?.database_collections.bills !== undefined
                    ? `${systemStatus.database_collections.bills} bills indexed`
                    : healthError
                      ? "API unreachable"
                      : "MongoDB disconnected"}
                </p>
              )}
            </div>
          </Link>

          <Link
            href="/settings"
            className="flex items-start gap-3 rounded-xl border border-border bg-background p-3.5 transition-colors hover:border-foreground/20 hover:bg-muted/30"
          >
            <Mail className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-medium text-muted-foreground">
                  Gmail Source
                </p>
                {!isAuthLoading && (
                  <Badge
                    variant="outline"
                    className={
                      authStatus?.connected
                        ? "h-4 border-emerald-200 bg-emerald-50 px-1.5 py-0 text-[10px] text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
                        : "h-4 px-1.5 py-0 text-[10px]"
                    }
                  >
                    {authStatus?.connected
                      ? "Connected"
                      : authStatus?.needs_reauth
                        ? "Reconnect"
                        : "Disconnected"}
                  </Badge>
                )}
              </div>
              {isAuthLoading ? (
                <Skeleton className="mt-1.5 h-4 w-32" />
              ) : (
                <p className="mt-1 truncate text-xs font-semibold text-foreground">
                  {authStatus?.connected
                    ? authStatus.last_synced
                      ? `Synced ${formatRelativeTime(authStatus.last_synced)}`
                      : authStatus.email ?? "Ready to sync"
                    : "Connect in Settings"}
                </p>
              )}
            </div>
          </Link>

          <Link
            href="/status"
            className="flex items-start gap-3 rounded-xl border border-border bg-background p-3.5 transition-colors hover:border-foreground/20 hover:bg-muted/30"
          >
            <Server className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-muted-foreground">
                Wave 1 Parsers
              </p>
              {isStatusLoading ? (
                <Skeleton className="mt-1.5 h-4 w-28" />
              ) : systemStatus ? (
                <p className="mt-1 truncate text-xs font-semibold text-foreground">
                  {systemStatus.summary.services_parsers_ready}/
                  {systemStatus.summary.services_active_wave} active ready ·{" "}
                  {systemStatus.summary.services_coming_soon} Wave 2 soon
                </p>
              ) : (
                <p className="mt-1 text-xs text-muted-foreground">Unavailable</p>
              )}
            </div>
          </Link>

          <Link
            href="/status"
            className="flex items-start gap-3 rounded-xl border border-border bg-background p-3.5 transition-colors hover:border-foreground/20 hover:bg-muted/30"
          >
            <Activity className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-muted-foreground">
                Platform Features
              </p>
              {isStatusLoading ? (
                <Skeleton className="mt-1.5 h-4 w-28" />
              ) : systemStatus ? (
                <p className="mt-1 truncate text-xs font-semibold text-foreground">
                  {systemStatus.summary.features_live}/
                  {systemStatus.summary.features_total} live ·{" "}
                  {systemStatus.summary.verticals_with_data} verticals w/ data
                </p>
              ) : (
                <p className="mt-1 text-xs text-muted-foreground">Unavailable</p>
              )}
            </div>
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
