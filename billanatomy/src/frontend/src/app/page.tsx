"use client";

import { CheckCircle2, AlertTriangle, XCircle, Database, Server, Layers } from "lucide-react";

import { GmailConnectionCard } from "@/components/auth";
import { AppShell } from "@/components/layout";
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
import { useHealth } from "@/hooks";
import { API_BASE_URL } from "@/lib/api";
import { DETAIL_LEVEL_META, VERTICAL_META } from "@/lib/constants";
import { formatINR } from "@/lib/utils";

export default function HomePage() {
  const { data: health, isLoading, isValidating, error, mutate } = useHealth();

  const verticals = Object.values(VERTICAL_META).filter(
    (v) => v.id !== "other"
  );

  return (
    <AppShell
      title="Overview"
      subtitle="System health and Gmail source connection"
    >
      <div className="space-y-6">
        {/* Top KPI-style scaffold status strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Backend API</span>
                <Server className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {isLoading ? (
                  <Skeleton className="h-8 w-28" />
                ) : error ? (
                  "Offline"
                ) : (
                  `v${health?.version ?? "0.2.0"}`
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              {API_BASE_URL}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>MongoDB Status</span>
                <Database className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight capitalize">
                {isLoading ? (
                  <Skeleton className="h-8 w-32" />
                ) : error ? (
                  "Unreachable"
                ) : (
                  health?.db ?? "disconnected"
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              PyMongo Async + Beanie ODM
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="flex items-center justify-between text-xs">
                <span>Currency Formatting</span>
                <Layers className="h-4 w-4 text-muted-foreground" />
              </CardDescription>
              <CardTitle className="text-2xl font-bold tracking-tight">
                {formatINR(142000)}
              </CardTitle>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              en-IN grouping verified
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardDescription className="text-xs">
                Detail Coverage Badges
              </CardDescription>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {Object.entries(DETAIL_LEVEL_META).map(([key, meta]) => (
                  <Badge key={key} variant="outline" className={meta.className}>
                    {meta.label}
                  </Badge>
                ))}
              </div>
            </CardHeader>
            <CardContent className="text-xs text-muted-foreground">
              Bill schema &amp; detail tracking active
            </CardContent>
          </Card>
        </div>

        {/* Gmail OAuth Connection Card */}
        <GmailConnectionCard compact />

        {/* Backend Health Verification Card */}
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-4">
            <div>
              <CardTitle>System Health Check</CardTitle>
              <CardDescription>
                Live check against <code className="font-mono text-xs">GET /api/health</code>
              </CardDescription>
            </div>
            <Button
              size="sm"
              onClick={() => void mutate()}
              disabled={isValidating}
            >
              {isValidating ? "Checking…" : "Re-check Health"}
            </Button>
          </CardHeader>
          <Separator />
          <CardContent className="pt-4">
            {isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-5 w-64" />
                <Skeleton className="h-4 w-48" />
              </div>
            ) : error ? (
              <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50/70 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                <XCircle className="mt-0.5 h-5 w-5 shrink-0" />
                <div>
                  <p className="font-medium">Could not reach FastAPI backend</p>
                  <p className="mt-1 text-xs opacity-90">
                    Start the backend with{" "}
                    <code className="font-mono">
                      uvicorn app.main:app --reload
                    </code>{" "}
                    on {API_BASE_URL} and click Re-check Health.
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
                    Start your MongoDB service and click Re-check Health — the
                    backend will reconnect automatically.
                  </p>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Design Palette Preview */}
        <Card>
          <CardHeader>
            <CardTitle>Vertical Palette Tokens</CardTitle>
            <CardDescription>
              Configured from <code className="font-mono text-xs">.agents/design/color-system.md</code>
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
              {verticals.map((vertical) => (
                <div
                  key={vertical.id}
                  className="flex items-center gap-2.5 rounded-lg border border-border bg-background px-3 py-2.5"
                >
                  <span
                    className="h-3 w-3 shrink-0 rounded-full"
                    style={{ backgroundColor: vertical.color }}
                  />
                  <span className="truncate text-xs font-medium">
                    {vertical.label}
                  </span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
