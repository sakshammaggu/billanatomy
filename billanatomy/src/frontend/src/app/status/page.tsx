"use client";

import {
  Activity,
  Database,
  Layers,
  RefreshCw,
  Server,
  ShieldCheck,
  XCircle,
} from "lucide-react";

import { AppShell } from "@/components/layout";
import {
  InfraStatusBadge,
  LiveFeaturesMatrix,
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
import { useSystemStatus } from "@/hooks";
import { getApiErrorMessage } from "@/lib/api";
import { DETAIL_LEVEL_META } from "@/lib/constants";
import { formatBillDate } from "@/lib/utils";

function formatUptime(seconds: number): string {
  if (seconds < 60) {
    return `${Math.round(seconds)}s`;
  }
  const mins = Math.floor(seconds / 60);
  if (mins < 60) {
    return `${mins}m ${Math.round(seconds % 60)}s`;
  }
  const hours = Math.floor(mins / 60);
  return `${hours}h ${mins % 60}m`;
}

export default function SystemStatusPage() {
  const {
    data: status,
    isLoading,
    isValidating,
    error,
    mutate,
  } = useSystemStatus();

  return (
    <AppShell
      title="System & Feature Status"
      subtitle="Live runtime introspection across infrastructure, verticals, services, parsers, and features"
    >
      <div className="space-y-6">
        {/* Top Live Status Banner */}
        <Card>
          <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle>Live Runtime Diagnostics</CardTitle>
                {isLoading ? (
                  <Skeleton className="h-5 w-20 rounded-full" />
                ) : error || !status ? (
                  <Badge
                    variant="outline"
                    className="border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
                  >
                    API Unreachable
                  </Badge>
                ) : status.overall_status === "healthy" ? (
                  <Badge
                    variant="outline"
                    className="border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
                  >
                    All Core Systems Healthy
                  </Badge>
                ) : (
                  <Badge
                    variant="outline"
                    className="border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
                  >
                    Degraded Mode
                  </Badge>
                )}
              </div>
              <CardDescription>
                {status ? (
                  <>
                    Checked {formatBillDate(status.checked_at, "MMM d, h:mm:ss a")}{" "}
                    · {status.app_name} v{status.version} ({status.environment}) ·
                    Uptime {formatUptime(status.uptime_seconds)}
                  </>
                ) : (
                  "Streaming live backend route, parser registry, and MongoDB collection status via GET /api/status"
                )}
              </CardDescription>
            </div>

            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void mutate()}
              disabled={isValidating}
              className="gap-1.5"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${isValidating ? "animate-spin" : ""}`}
              />
              <span>{isValidating ? "Refreshing…" : "Refresh Status"}</span>
            </Button>
          </CardHeader>

          {error && (
            <>
              <Separator />
              <CardContent className="pt-4">
                <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50/70 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                  <XCircle className="mt-0.5 h-5 w-5 shrink-0" />
                  <div>
                    <p className="font-medium">
                      Unable to fetch live status from FastAPI
                    </p>
                    <p className="mt-1 text-xs opacity-90">
                      {getApiErrorMessage(
                        error,
                        "Ensure FastAPI backend is running on port 8000."
                      )}
                    </p>
                  </div>
                </div>
              </CardContent>
            </>
          )}
        </Card>

        {/* Summary KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Verticals Active</span>
                <Layers className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isLoading ? (
                  <Skeleton className="h-8 w-20" />
                ) : status ? (
                  `${status.summary.verticals_with_active_catalog} / ${status.summary.verticals_total}`
                ) : (
                  "—"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {status
                ? `${status.summary.verticals_with_data} vertical(s) with stored bills`
                : "Awaiting backend status"}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Services &amp; Parsers</span>
                <Server className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isLoading ? (
                  <Skeleton className="h-8 w-24" />
                ) : status ? (
                  `${status.summary.services_active_wave} / ${status.summary.services_total}`
                ) : (
                  "—"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {status
                ? `${status.summary.services_parsers_ready} parser(s) ready · ${status.summary.services_coming_soon} Wave 2 soon`
                : "Awaiting backend status"}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Platform Features</span>
                <Activity className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isLoading ? (
                  <Skeleton className="h-8 w-24" />
                ) : status ? (
                  `${status.summary.features_live} / ${status.summary.features_total} Live`
                ) : (
                  "—"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {status
                ? `${status.summary.features_partial} in progress · ${status.summary.features_planned} planned`
                : "Awaiting backend status"}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Stored Bills &amp; Emails</span>
                <Database className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isLoading ? (
                  <Skeleton className="h-8 w-20" />
                ) : status?.database_collections.bills !== null &&
                  status?.database_collections.bills !== undefined ? (
                  `${status.database_collections.bills}`
                ) : (
                  "Offline"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {status?.database_collections.processed_emails !== null &&
              status?.database_collections.processed_emails !== undefined
                ? `${status.database_collections.processed_emails} emails · ${status.database_collections.merchants ?? 0} merchants`
                : "MongoDB disconnected"}
            </CardContent>
          </Card>
        </div>

        {/* Core Infrastructure & MongoDB Telemetry */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-muted-foreground" />
              <span>Infrastructure &amp; Connections</span>
            </CardTitle>
            <CardDescription>
              Live FastAPI, MongoDB, Gmail OAuth2, and Fernet security state
            </CardDescription>
          </CardHeader>
          <Separator />
          <CardContent className="space-y-4 pt-4">
            {isLoading ? (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {Array.from({ length: 4 }).map((_, idx) => (
                  <Skeleton key={idx} className="h-24 w-full rounded-xl" />
                ))}
              </div>
            ) : status ? (
              <>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {status.infrastructure.map((item) => (
                    <div
                      key={item.id}
                      className="min-w-0 rounded-xl border border-border bg-background p-4"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <p className="min-w-0 flex-1 text-sm font-semibold">
                          {item.name}
                        </p>
                        <InfraStatusBadge status={item.status} />
                      </div>
                      <p className="mt-1.5 text-xs text-muted-foreground">
                        {item.summary}
                      </p>
                    </div>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:grid-cols-7">
                  {(
                    [
                      ["bills", status.database_collections.bills],
                      ["reviewed", status.database_collections.reviewed_bills],
                      ["emails", status.database_collections.processed_emails],
                      ["merchants", status.database_collections.merchants],
                      ["sync_states", status.database_collections.sync_states],
                      ["oauth_creds", status.database_collections.oauth_credentials],
                      ["oauth_states", status.database_collections.oauth_states],
                    ] as const
                  ).map(([label, count]) => (
                    <div
                      key={label}
                      className="rounded-lg border border-border bg-muted/30 px-3 py-2 text-center"
                    >
                      <p className="font-mono text-[11px] text-muted-foreground">
                        {label}
                      </p>
                      <p className="mt-0.5 text-base font-semibold text-foreground">
                        {count === null || count === undefined ? "—" : count}
                      </p>
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted-foreground">
                  <span>Bill detail coverage:</span>
                  {status.detail_levels.map((level) => {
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
              </>
            ) : null}
          </CardContent>
        </Card>

        {/* All Spending Verticals Live Status */}
        <Card>
          <CardHeader>
            <CardTitle>Spending Verticals Status</CardTitle>
            <CardDescription>
              Live status, provider coverage, parser readiness, and MongoDB bill
              totals across all 8 verticals
            </CardDescription>
          </CardHeader>
          <Separator />
          <CardContent className="pt-4">
            <LiveVerticalsGrid
              verticals={status?.verticals}
              isLoading={isLoading}
            />
          </CardContent>
        </Card>

        {/* All Services & Parsers Live Status */}
        <Card>
          <CardHeader>
            <CardTitle>Services &amp; Parsers Status</CardTitle>
            <CardDescription>
              Live rollout wave, parser module discovery, Gmail sync readiness,
              and per-service bill counts
            </CardDescription>
          </CardHeader>
          <Separator />
          <CardContent className="pt-4">
            <LiveServicesGrid
              services={status?.services}
              isLoading={isLoading}
            />
          </CardContent>
        </Card>

        {/* All Platform Features Matrix */}
        <Card>
          <CardHeader>
            <CardTitle>Platform Features &amp; Roadmap Matrix</CardTitle>
            <CardDescription>
              Dynamically verified from live mounted FastAPI routes, parser
              discovery, OAuth config, and MongoDB collections
            </CardDescription>
          </CardHeader>
          <Separator />
          <CardContent className="pt-4">
            <LiveFeaturesMatrix
              features={status?.features}
              isLoading={isLoading}
            />
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
