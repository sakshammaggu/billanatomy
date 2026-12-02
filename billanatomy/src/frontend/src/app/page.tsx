"use client";

import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Database,
  Layers,
  Mail,
  Server,
  XCircle,
} from "lucide-react";

import { GmailConnectionCard } from "@/components/auth";
import { AppShell } from "@/components/layout";
import {
  FeatureStatusBadge,
  LiveServicesGrid,
  LiveVerticalsGrid,
} from "@/components/status";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuthStatus, useHealth, useSystemStatus } from "@/hooks";
import { API_BASE_URL } from "@/lib/api";
import { DETAIL_LEVEL_META } from "@/lib/constants";

export default function HomePage() {
  const { data: health, isLoading: isHealthLoading, isValidating, error: healthError, mutate: mutateHealth } = useHealth();
  const { data: authStatus, isLoading: isAuthLoading } = useAuthStatus();
  const {
    data: systemStatus,
    isLoading: isStatusLoading,
    isValidating: isStatusValidating,
    error: statusError,
    mutate: mutateStatus,
  } = useSystemStatus();

  const handleRefreshAll = () => {
    void mutateHealth();
    void mutateStatus();
  };

  return (
    <AppShell
      title="Overview"
      subtitle="Live system health, Gmail OAuth connection, and platform feature status"
    >
      <div className="space-y-6">
        {/* Top Live Status KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Backend &amp; MongoDB</span>
                <Database className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight capitalize">
                {isHealthLoading ? (
                  <Skeleton className="h-8 w-28" />
                ) : healthError ? (
                  "Offline"
                ) : (
                  health?.db ?? "disconnected"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {health ? `v${health.version} · ` : ""}
              {systemStatus?.database_collections.bills !== null &&
              systemStatus?.database_collections.bills !== undefined
                ? `${systemStatus.database_collections.bills} bills stored`
                : API_BASE_URL}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Gmail Source</span>
                <Mail className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isAuthLoading ? (
                  <Skeleton className="h-8 w-28" />
                ) : authStatus?.connected ? (
                  "Connected"
                ) : authStatus?.needs_reauth ? (
                  "Reconnect"
                ) : authStatus?.configured === false ? (
                  "Setup Needed"
                ) : (
                  "Disconnected"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="truncate text-xs text-muted-foreground">
              {authStatus?.email ?? "Authorize Gmail to sync receipts"}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Services &amp; Parsers</span>
                <Server className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isStatusLoading ? (
                  <Skeleton className="h-8 w-24" />
                ) : systemStatus ? (
                  `${systemStatus.summary.services_active_wave}/${systemStatus.summary.services_total} Active`
                ) : (
                  "—"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {systemStatus
                ? `${systemStatus.summary.services_parsers_ready} parsers ready · ${systemStatus.summary.services_coming_soon} Wave 2 soon`
                : "Backend status unavailable"}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Platform Features</span>
                <Activity className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isStatusLoading ? (
                  <Skeleton className="h-8 w-24" />
                ) : systemStatus ? (
                  `${systemStatus.summary.features_live}/${systemStatus.summary.features_total} Live`
                ) : (
                  "—"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {systemStatus
                ? `${systemStatus.summary.features_partial} in progress · ${systemStatus.summary.features_planned} planned`
                : "Backend status unavailable"}
            </CardContent>
          </Card>
        </div>

        {/* Gmail OAuth Connection Card */}
        <GmailConnectionCard compact />

        {/* Live Verticals Status (from GET /api/status) */}
        <Card>
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-muted-foreground" />
                <span>Live Verticals &amp; Coverage Status</span>
              </CardTitle>
              <CardDescription>
                Real-time status, provider readiness, and MongoDB bill totals
                fetched from <code className="font-mono text-xs">GET /api/status</code>
              </CardDescription>
            </div>
            <Button asChild variant="outline" size="sm" className="gap-1.5">
              <Link href="/status">
                <span>Full System Status</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Button>
          </CardHeader>
          <Separator />
          <CardContent className="space-y-4 pt-4">
            {statusError ? (
              <p className="text-sm text-destructive">
                Could not load live verticals status from backend.
              </p>
            ) : (
              <>
                <LiveVerticalsGrid
                  verticals={systemStatus?.verticals}
                  isLoading={isStatusLoading}
                  compact
                />
                {systemStatus && (
                  <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted-foreground">
                    <span>Live bill detail coverage:</span>
                    {systemStatus.detail_levels.map((level) => {
                      const meta = DETAIL_LEVEL_META[level.id];
                      return (
                        <Badge
                          key={level.id}
                          variant="outline"
                          className={meta?.className}
                        >
                          {level.label}:{" "}
                          {level.bill_count === null ? "—" : level.bill_count}
                        </Badge>
                      );
                    })}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>

        {/* Live Services & Platform Features Snapshot */}
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <Card className="min-w-0">
            <CardHeader className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <CardTitle>Services Rollout &amp; Parsers</CardTitle>
                <CardDescription>
                  Live service catalog and parser availability
                </CardDescription>
              </div>
              <Button asChild variant="ghost" size="sm" className="shrink-0">
                <Link href="/status">Inspect →</Link>
              </Button>
            </CardHeader>
            <Separator />
            <CardContent className="pt-4">
              <LiveServicesGrid
                services={systemStatus?.services}
                isLoading={isStatusLoading}
                compact
              />
            </CardContent>
          </Card>

          <Card className="min-w-0">
            <CardHeader className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <CardTitle>Features &amp; Capabilities</CardTitle>
                <CardDescription>
                  Live route &amp; module status across the full roadmap
                </CardDescription>
              </div>
              <Button asChild variant="ghost" size="sm" className="shrink-0">
                <Link href="/status">View All →</Link>
              </Button>
            </CardHeader>
            <Separator />
            <CardContent className="pt-4">
              {isStatusLoading ? (
                <div className="space-y-2.5">
                  {Array.from({ length: 6 }).map((_, idx) => (
                    <Skeleton key={idx} className="h-10 w-full rounded-lg" />
                  ))}
                </div>
              ) : systemStatus ? (
                <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
                  {systemStatus.features.map((feat) => (
                    <div
                      key={feat.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm font-medium text-foreground">
                          {feat.name}
                        </p>
                        <p className="truncate text-xs text-muted-foreground">
                          {feat.target_pr} · {feat.summary}
                        </p>
                      </div>
                      <FeatureStatusBadge status={feat.status} />
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  Feature status unavailable.
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Backend Health Verification Card */}
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div>
              <CardTitle>System Health Check</CardTitle>
              <CardDescription>
                Live check against <code className="font-mono text-xs">GET /api/health</code> and{" "}
                <code className="font-mono text-xs">GET /api/status</code>
              </CardDescription>
            </div>
            <Button
              size="sm"
              onClick={handleRefreshAll}
              disabled={isValidating || isStatusValidating}
            >
              {isValidating || isStatusValidating ? "Checking…" : "Re-check All"}
            </Button>
          </CardHeader>
          <Separator />
          <CardContent className="pt-4">
            {isHealthLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-5 w-64" />
                <Skeleton className="h-4 w-48" />
              </div>
            ) : healthError ? (
              <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50/70 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                <XCircle className="mt-0.5 h-5 w-5 shrink-0" />
                <div>
                  <p className="font-medium">Could not reach FastAPI backend</p>
                  <p className="mt-1 text-xs opacity-90">
                    Start the backend with{" "}
                    <code className="font-mono">
                      uvicorn app.main:app --reload
                    </code>{" "}
                    on {API_BASE_URL} and click Re-check All.
                  </p>
                </div>
              </div>
            ) : health?.status === "healthy" ? (
              <div className="flex items-start gap-3 rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" />
                <div>
                  <p className="font-medium">
                    Backend healthy and MongoDB connected
                  </p>
                  <p className="mt-1 text-xs opacity-90">
                    FastAPI v{health.version} is serving requests and Beanie ODM
                    initialized cleanly.
                  </p>
                </div>
              </div>
            ) : (
              <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50/70 p-4 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
                <div>
                  <p className="font-medium">
                    FastAPI is running, but MongoDB is disconnected
                  </p>
                  <p className="mt-1 text-xs opacity-90">
                    Start your MongoDB service and click Re-check All — the
                    backend will reconnect automatically.
                  </p>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
