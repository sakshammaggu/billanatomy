"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Database,
  Layers,
  Mail,
  Receipt,
  Server,
  Upload,
  XCircle,
} from "lucide-react";
import { useSWRConfig } from "swr";

import { GmailConnectionCard } from "@/components/auth";
import { BillCard, OrderDetailDrawer } from "@/components/bills";
import {
  BillListSkeleton,
  EmptyState,
  KPICard,
} from "@/components/dashboard";
import { AppShell, ServiceSubsectionBar } from "@/components/layout";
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
import {
  SYSTEM_STATUS_SWR_KEY,
  isBillsCacheKey,
  useAuthStatus,
  useBills,
  useHealth,
  useSystemStatus,
} from "@/hooks";
import { API_BASE_URL, getApiErrorMessage, uploadBillPdf } from "@/lib/api";
import { DETAIL_LEVEL_META } from "@/lib/constants";
import { formatINR } from "@/lib/utils";
import type { Vertical } from "@/types";

const SUBSECTION_VERTICALS: Array<{ id: Vertical; label: string }> = [
  { id: "food", label: "Food" },
  { id: "rides", label: "Rides" },
  { id: "quick_commerce", label: "Quick Commerce" },
  { id: "events", label: "Events" },
];

export default function HomePage() {
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedBillId, setSelectedBillId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [filterVertical, setFilterVertical] = useState<Vertical>("quick_commerce");
  const [filterService, setFilterService] = useState<string | null>(null);
  const [useVerticalFilter, setUseVerticalFilter] = useState(false);
  const [isUploadingPdf, setIsUploadingPdf] = useState(false);
  const [uploadNotice, setUploadNotice] = useState("");
  const [uploadError, setUploadError] = useState("");

  const {
    data: health,
    isLoading: isHealthLoading,
    isValidating,
    error: healthError,
    mutate: mutateHealth,
  } = useHealth();
  const { data: authStatus, isLoading: isAuthLoading } = useAuthStatus();
  const {
    data: systemStatus,
    isLoading: isStatusLoading,
    isValidating: isStatusValidating,
    error: statusError,
    mutate: mutateStatus,
  } = useSystemStatus();

  const billsQueryParams = useVerticalFilter
    ? {
        vertical: filterVertical,
        service: filterService ?? undefined,
        limit: 5,
        sort_by: "order_date" as const,
      }
    : { limit: 5, sort_by: "order_date" as const };

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills(billsQueryParams);

  const handleRefreshAll = () => {
    void mutateHealth();
    void mutateStatus();
    void mutateBills();
  };

  const handlePdfUpload = async (
    event: React.ChangeEvent<HTMLInputElement>
  ) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) {
      return;
    }
    setUploadError("");
    setUploadNotice("");
    setIsUploadingPdf(true);
    try {
      const result = await uploadBillPdf(file, { save: true });
      setUploadNotice(result.message);
      await Promise.all([
        mutateBills(),
        mutateGlobal(isBillsCacheKey),
        mutateGlobal(SYSTEM_STATUS_SWR_KEY),
      ]);
      if (result.bill?.id) {
        setSelectedBillId(result.bill.id);
        setDrawerOpen(true);
      }
    } catch (err) {
      setUploadError(getApiErrorMessage(err, "Failed to parse uploaded PDF."));
    } finally {
      setIsUploadingPdf(false);
    }
  };

  const storedBillsCount = systemStatus?.database_collections.bills;

  return (
    <AppShell
      title="Overview"
      subtitle="Live system health, Gmail OAuth connection, recent bills, and platform feature status"
    >
      <div className="space-y-6">
        {/* Top Live Status KPI Strip */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KPICard
            label="Backend & MongoDB"
            value={
              healthError
                ? "Offline"
                : (health?.db ?? "disconnected").replace(/^\w/, (c) =>
                    c.toUpperCase()
                  )
            }
            subtitle={`${health ? `v${health.version} · ` : ""}${
              storedBillsCount !== null && storedBillsCount !== undefined
                ? `${storedBillsCount} bills stored`
                : API_BASE_URL
            }`}
            icon={<Database className="h-4 w-4" />}
            isLoading={isHealthLoading}
          />

          <KPICard
            label="Gmail Source"
            value={
              authStatus?.connected
                ? "Connected"
                : authStatus?.needs_reauth
                  ? "Reconnect"
                  : authStatus?.configured === false
                    ? "Setup Needed"
                    : "Disconnected"
            }
            subtitle={authStatus?.email ?? "Authorize Gmail to sync receipts"}
            icon={<Mail className="h-4 w-4" />}
            isLoading={isAuthLoading}
            href="/settings"
          />

          <KPICard
            label="Services & Parsers"
            value={
              systemStatus
                ? `${systemStatus.summary.services_active_wave}/${systemStatus.summary.services_total} Active`
                : "—"
            }
            subtitle={
              systemStatus
                ? `${systemStatus.summary.services_parsers_ready} parsers ready · ${systemStatus.summary.services_coming_soon} Wave 2 soon`
                : "Backend status unavailable"
            }
            icon={<Server className="h-4 w-4" />}
            isLoading={isStatusLoading}
            href="/status"
          />

          <KPICard
            label="Platform Features"
            value={
              systemStatus
                ? `${systemStatus.summary.features_live}/${systemStatus.summary.features_total} Live`
                : "—"
            }
            subtitle={
              systemStatus
                ? `${systemStatus.summary.features_partial} in progress · ${systemStatus.summary.features_planned} planned`
                : "Backend status unavailable"
            }
            icon={<Activity className="h-4 w-4" />}
            isLoading={isStatusLoading}
            href="/status"
          />
        </div>

        {/* Gmail OAuth Connection Card */}
        <GmailConnectionCard compact />

        {/* Recent Captured Bills Preview (BillCard + OrderDetailDrawer + ServiceSubsectionBar) */}
        <Card>
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Receipt className="h-4 w-4 text-muted-foreground" />
                <span>Recent Captured Bills</span>
              </CardTitle>
              <CardDescription>
                Live receipts synced from Gmail (including Blinkit invoice links
                &amp; PDFs) or uploaded directly — click any order to inspect
                its full breakdown.
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                ref={pdfInputRef}
                type="file"
                accept="application/pdf,.pdf"
                className="hidden"
                onChange={(e) => void handlePdfUpload(e)}
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isUploadingPdf}
                onClick={() => pdfInputRef.current?.click()}
                className="gap-1.5"
              >
                <Upload className="h-3.5 w-3.5" />
                <span>{isUploadingPdf ? "Uploading…" : "Upload PDF"}</span>
              </Button>
            </div>
          </CardHeader>

          <Separator />

          <CardContent className="space-y-4 pt-4">
            {/* Interactive Vertical & Service Subsection Filter Preview */}
            <div className="flex flex-col gap-2.5">
              <div className="flex flex-wrap items-center gap-1.5">
                <Button
                  type="button"
                  size="xs"
                  variant={!useVerticalFilter ? "default" : "outline"}
                  onClick={() => {
                    setUseVerticalFilter(false);
                    setFilterService(null);
                  }}
                >
                  All Recent
                </Button>
                {SUBSECTION_VERTICALS.map((v) => {
                  const isActive =
                    useVerticalFilter && filterVertical === v.id;
                  return (
                    <Button
                      key={v.id}
                      type="button"
                      size="xs"
                      variant={isActive ? "default" : "outline"}
                      onClick={() => {
                        setUseVerticalFilter(true);
                        setFilterVertical(v.id);
                        setFilterService(null);
                      }}
                    >
                      {v.label}
                    </Button>
                  );
                })}
              </div>

              {useVerticalFilter && (
                <ServiceSubsectionBar
                  vertical={filterVertical}
                  activeService={filterService ?? undefined}
                  onSelectService={(svc) => setFilterService(svc)}
                />
              )}
            </div>

            {uploadError && (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50/70 p-3 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{uploadError}</span>
              </div>
            )}

            {uploadNotice && !uploadError && (
              <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{uploadNotice}</span>
              </div>
            )}

            {isBillsLoading ? (
              <BillListSkeleton count={3} />
            ) : billsError ? (
              <p className="text-sm text-destructive">
                {getApiErrorMessage(
                  billsError,
                  "Unable to load captured bills from backend."
                )}
              </p>
            ) : !billsData || billsData.items.length === 0 ? (
              <EmptyState
                title="No bills captured yet"
                description={
                  useVerticalFilter
                    ? "No synced bills match this vertical or service filter yet. Try syncing Gmail or uploading a PDF invoice."
                    : "Connect Gmail and click Sync Now (or upload a PDF invoice) to see itemized orders, hidden fees, and breakdowns here."
                }
                actionLabel={
                  authStatus?.connected ? "Upload PDF Invoice" : "Connect Gmail"
                }
                actionHref={authStatus?.connected ? undefined : "/settings"}
                onAction={
                  authStatus?.connected
                    ? () => pdfInputRef.current?.click()
                    : undefined
                }
                secondaryActionLabel={
                  useVerticalFilter ? "Show All Recent" : undefined
                }
                onSecondaryAction={
                  useVerticalFilter
                    ? () => {
                        setUseVerticalFilter(false);
                        setFilterService(null);
                      }
                    : undefined
                }
              />
            ) : (
              <div className="space-y-2.5">
                {billsData.items.map((bill) => (
                  <BillCard
                    key={bill.id}
                    bill={bill}
                    selected={drawerOpen && selectedBillId === bill.id}
                    onSelect={(item) => {
                      setSelectedBillId(item.id);
                      setDrawerOpen(true);
                    }}
                  />
                ))}
                <div className="flex items-center justify-between pt-1 text-xs text-muted-foreground">
                  <span>
                    Showing {billsData.items.length} of {billsData.total} bills
                  </span>
                  <span>
                    Page total:{" "}
                    {formatINR(
                      billsData.items.reduce((acc, b) => acc + b.total_paid, 0),
                      { showDecimals: true }
                    )}
                  </span>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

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
                fetched from{" "}
                <code className="font-mono text-xs">GET /api/status</code>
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
                Live check against{" "}
                <code className="font-mono text-xs">GET /api/health</code> and{" "}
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

      <OrderDetailDrawer
        billId={selectedBillId}
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
      />
    </AppShell>
  );
}
