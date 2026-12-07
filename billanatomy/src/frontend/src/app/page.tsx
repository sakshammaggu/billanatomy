"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Filter,
  IndianRupee,
  Percent,
  Receipt,
  ShoppingBag,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { useSWRConfig } from "swr";

import { GmailConnectionCard } from "@/components/auth";
import { BillCard, OrderDetailDrawer } from "@/components/bills";
import {
  BillListSkeleton,
  DetailCoverageBadge,
  EmptyState,
  InsightsPanel,
  KPICard,
  LiveSystemPulse,
  MonthPicker,
  SpendByVerticalBar,
  SpendTimelineCard,
  type OverviewInsightItem,
} from "@/components/dashboard";
import { AppShell, ServiceSubsectionBar } from "@/components/layout";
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
import {
  SYSTEM_STATUS_SWR_KEY,
  isBillsCacheKey,
  useAuthStatus,
  useBills,
  useFeeStats,
  useHealth,
  useOverviewStats,
  useSystemStatus,
  useTimelineStats,
} from "@/hooks";
import { getApiErrorMessage, uploadBillPdf } from "@/lib/api";
import { VERTICAL_META, isRouteReady } from "@/lib/constants";
import {
  formatINR,
  formatMonthLabel,
  formatRelativeTime,
  getLocalTimezoneOffsetMinutes,
  getMonthDateBounds,
  isValidMonthKey,
  shiftMonthKey,
} from "@/lib/utils";
import type { Vertical } from "@/types";

const SUBSECTION_VERTICALS: Array<{ id: Vertical; label: string }> = [
  { id: "food", label: "Food" },
  { id: "rides", label: "Rides" },
  { id: "quick_commerce", label: "Quick Commerce" },
  { id: "events", label: "Events" },
];

const ALL_VERTICAL_IDS = new Set<string>(Object.keys(VERTICAL_META));
const PAGE_SIZE_OPTIONS = [5, 10, 20] as const;
const NOOP_SUBSCRIBE = () => () => {};
const getServerTzOffset = () => 330;

interface UrlSyncPayload {
  month: string | null;
  vertical: Vertical | null;
  service: string | null;
  attention: boolean;
}

function UrlOverviewSync({
  onApplyUrlState,
}: {
  onApplyUrlState: (payload: UrlSyncPayload) => void;
}) {
  const searchParams = useSearchParams();
  const lastAppliedQueryRef = useRef<string | null>(null);
  const queryKey = searchParams.toString();

  useEffect(() => {
    if (lastAppliedQueryRef.current === queryKey) {
      return;
    }
    const previousQuery = lastAppliedQueryRef.current;
    lastAppliedQueryRef.current = queryKey;

    const rawMonth = searchParams.get("month");
    const rawVertical = searchParams.get("vertical");
    const rawService = searchParams.get("service");
    const rawAttention = searchParams.get("attention");

    const parsedMonth = isValidMonthKey(rawMonth)
      ? rawMonth
      : rawMonth === "all"
        ? "all"
        : previousQuery !== null &&
            previousQuery.includes("month=") &&
            queryKey === ""
          ? "all"
          : null;
    const parsedVertical =
      rawVertical && ALL_VERTICAL_IDS.has(rawVertical)
        ? (rawVertical as Vertical)
        : null;
    const parsedService =
      rawService && rawService.trim().length > 0 ? rawService.trim() : null;
    const parsedAttention = rawAttention === "1" || rawAttention === "true";

    if (
      previousQuery !== null ||
      parsedMonth !== null ||
      parsedVertical !== null ||
      parsedAttention
    ) {
      onApplyUrlState({
        month: parsedMonth,
        vertical: parsedVertical,
        service: parsedService,
        attention: parsedAttention,
      });
    }
  }, [queryKey, searchParams, onApplyUrlState]);

  return null;
}

function computeMoMTrend(
  current: number | undefined,
  previous: number | undefined,
  prevShortLabel: string | null
): {
  trend?: string;
  direction: "up" | "down" | "neutral";
} {
  if (
    current === undefined ||
    previous === undefined ||
    previous <= 0 ||
    !prevShortLabel
  ) {
    return { direction: "neutral" };
  }
  const pct = Math.round(((current - previous) / previous) * 100);
  if (pct === 0) {
    return { trend: `0% vs ${prevShortLabel}`, direction: "neutral" };
  }
  const sign = pct > 0 ? "+" : "";
  return {
    trend: `${sign}${pct}% vs ${prevShortLabel}`,
    direction: pct > 0 ? "up" : "down",
  };
}

function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (el) {
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

export default function HomePage() {
  const router = useRouter();
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedBillId, setSelectedBillId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const [selectedMonth, setSelectedMonth] = useState<string>("all");
  const tzOffsetMinutes = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getLocalTimezoneOffsetMinutes,
    getServerTzOffset
  );

  const [useVerticalFilter, setUseVerticalFilter] = useState(false);
  const [filterVertical, setFilterVertical] =
    useState<Vertical>("quick_commerce");
  const [filterService, setFilterService] = useState<string | null>(null);
  const [needsAttentionOnly, setNeedsAttentionOnly] = useState(false);
  const [sortBy, setSortBy] = useState<"order_date" | "total_paid">(
    "order_date"
  );

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(10);

  const [isUploadingPdf, setIsUploadingPdf] = useState(false);
  const [uploadNotice, setUploadNotice] = useState("");
  const [uploadError, setUploadError] = useState("");

  const syncBrowserUrl = useCallback(
    (next: {
      month: string;
      vertical: Vertical | null;
      service: string | null;
      attention: boolean;
    }) => {
      if (typeof window === "undefined") {
        return;
      }
      const params = new URLSearchParams();
      if (next.month !== "all") {
        params.set("month", next.month);
      }
      if (next.vertical) {
        params.set("vertical", next.vertical);
        if (next.service) {
          params.set("service", next.service);
        }
      }
      if (next.attention) {
        params.set("attention", "1");
      }
      const qs = params.toString();
      const target = qs ? `/?${qs}` : "/";
      window.history.replaceState(null, "", target);
    },
    []
  );

  const handleApplyUrlState = useCallback((payload: UrlSyncPayload) => {
    if (payload.month !== null) {
      setSelectedMonth(payload.month);
    }
    if (payload.vertical) {
      setUseVerticalFilter(true);
      setFilterVertical(payload.vertical);
      setFilterService(payload.service);
    } else {
      setUseVerticalFilter(false);
      setFilterService(null);
    }
    setNeedsAttentionOnly(payload.attention);
    setPage(1);
  }, []);

  const monthBounds =
    selectedMonth !== "all" ? getMonthDateBounds(selectedMonth) : null;
  const prevMonthKey =
    selectedMonth !== "all" ? shiftMonthKey(selectedMonth, -1) : null;
  const prevMonthBounds = prevMonthKey
    ? getMonthDateBounds(prevMonthKey)
    : null;
  const prevMonthShort = prevMonthKey
    ? formatMonthLabel(prevMonthKey, "short").split(" ")[0]
    : null;

  const statsDateParams = monthBounds
    ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
    : undefined;

  const {
    data: health,
    isLoading: isHealthLoading,
    error: healthError,
    mutate: mutateHealth,
  } = useHealth();
  const { data: authStatus, isLoading: isAuthLoading } = useAuthStatus();
  const { data: systemStatus, isLoading: isStatusLoading } = useSystemStatus();

  const {
    data: overview,
    isLoading: isOverviewLoading,
    error: overviewError,
  } = useOverviewStats(statsDateParams);

  const { data: prevOverview } = useOverviewStats(
    prevMonthBounds
      ? {
          date_from: prevMonthBounds.dateFrom,
          date_to: prevMonthBounds.dateTo,
        }
      : null
  );

  const { data: feeStats, isLoading: isFeeStatsLoading } = useFeeStats({
    ...statsDateParams,
    offender_threshold_pct: 25,
    offenders_limit: 5,
    tz_offset_minutes: tzOffsetMinutes,
  });

  const { data: monthlyTimeline, isLoading: isMonthlyTimelineLoading } =
    useTimelineStats({
      granularity: "month",
      tz_offset_minutes: tzOffsetMinutes,
    });

  const { data: dailyTimeline, isLoading: isDailyTimelineLoading } =
    useTimelineStats(
      monthBounds
        ? {
            granularity: "day",
            date_from: monthBounds.dateFrom,
            date_to: monthBounds.dateTo,
            tz_offset_minutes: tzOffsetMinutes,
          }
        : null
    );

  const billsQueryParams = {
    ...(monthBounds
      ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
      : {}),
    ...(useVerticalFilter
      ? { vertical: filterVertical, service: filterService ?? undefined }
      : {}),
    ...(needsAttentionOnly
      ? { detail_level: "totals_only,parsed_needs_check" }
      : {}),
    page,
    limit: pageSize,
    sort_by: sortBy,
    sort_desc: true,
  };

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills(billsQueryParams);

  const handleSelectMonth = (nextMonth: string) => {
    setSelectedMonth(nextMonth);
    setPage(1);
    syncBrowserUrl({
      month: nextMonth,
      vertical: useVerticalFilter ? filterVertical : null,
      service: useVerticalFilter ? filterService : null,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectVerticalFilter = (vertical: string | null) => {
    if (!vertical) {
      setUseVerticalFilter(false);
      setFilterService(null);
      setPage(1);
      syncBrowserUrl({
        month: selectedMonth,
        vertical: null,
        service: null,
        attention: needsAttentionOnly,
      });
      return;
    }
    const normalized = vertical as Vertical;
    setUseVerticalFilter(true);
    setFilterVertical(normalized);
    setFilterService(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vertical: normalized,
      service: null,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectServiceFilter = (serviceId: string | null) => {
    setFilterService(serviceId);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vertical: useVerticalFilter ? filterVertical : null,
      service: serviceId,
      attention: needsAttentionOnly,
    });
  };

  const handleToggleNeedsAttention = (forceState?: boolean) => {
    const nextState =
      typeof forceState === "boolean" ? forceState : !needsAttentionOnly;
    setNeedsAttentionOnly(nextState);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vertical: useVerticalFilter ? filterVertical : null,
      service: useVerticalFilter ? filterService : null,
      attention: nextState,
    });
    if (nextState) {
      scrollToSection("recent-bills");
    }
  };

  const handleClearBillFilters = () => {
    setUseVerticalFilter(false);
    setFilterService(null);
    setNeedsAttentionOnly(false);
    setSortBy("order_date");
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vertical: null,
      service: null,
      attention: false,
    });
  };

  const handleSelectInsight = (insight: OverviewInsightItem) => {
    if (insight.filterNeedsAttention) {
      setUseVerticalFilter(false);
      setFilterService(null);
      setNeedsAttentionOnly(true);
      setPage(1);
      syncBrowserUrl({
        month: selectedMonth,
        vertical: null,
        service: null,
        attention: true,
      });
      scrollToSection("recent-bills");
      return;
    }

    if (insight.filterVertical) {
      if (isRouteReady(VERTICAL_META[insight.filterVertical].href)) {
        router.push(VERTICAL_META[insight.filterVertical].href);
        return;
      }
      setNeedsAttentionOnly(false);
      setUseVerticalFilter(true);
      setFilterVertical(insight.filterVertical);
      setFilterService(null);
      setPage(1);
      syncBrowserUrl({
        month: selectedMonth,
        vertical: insight.filterVertical,
        service: null,
        attention: false,
      });
      scrollToSection("recent-bills");
      return;
    }

    if (insight.sortByAmount) {
      setSortBy("total_paid");
      setPage(1);
      scrollToSection("recent-bills");
      return;
    }

    scrollToSection("recent-bills");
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

  const periodDisplayTitle = monthBounds ? monthBounds.label : "All Time";
  const spendTrend = computeMoMTrend(
    overview?.total_spend,
    prevOverview?.total_spend,
    prevMonthShort
  );
  const feeTrend = computeMoMTrend(
    overview?.total_hidden_fees,
    prevOverview?.total_hidden_fees,
    prevMonthShort
  );
  const ordersTrend = computeMoMTrend(
    overview?.bill_count,
    prevOverview?.bill_count,
    prevMonthShort
  );
  const avgTrend = computeMoMTrend(
    overview?.avg_order_value,
    prevOverview?.avg_order_value,
    prevMonthShort
  );

  const feePctOfSpend =
    overview && overview.total_spend > 0
      ? ((overview.total_hidden_fees / overview.total_spend) * 100).toFixed(1)
      : "0.0";

  const hasActiveOrderFilter =
    useVerticalFilter || needsAttentionOnly || sortBy !== "order_date";
  const showGmailPrompt =
    !isAuthLoading &&
    (!authStatus?.connected ||
      authStatus?.needs_reauth ||
      (overview?.bill_count === 0 && !isOverviewLoading));

  const timelinePoints = monthBounds
    ? (dailyTimeline?.points ?? [])
    : (monthlyTimeline?.points ?? []);
  const isTimelineLoading = monthBounds
    ? isDailyTimelineLoading
    : isMonthlyTimelineLoading;

  return (
    <AppShell
      title="Overview"
      subtitle={`Spending intelligence · ${periodDisplayTitle}`}
    >
      <div className="space-y-6">
        {/* Sync URL query params without blocking static shell */}
        <Suspense fallback={null}>
          <UrlOverviewSync onApplyUrlState={handleApplyUrlState} />
        </Suspense>

        {/* Overview Toolbar: Period heading, MonthPicker, Detail Coverage pill, Upload PDF */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-foreground">
              Overview · {periodDisplayTitle}
            </h2>
            <p className="text-xs text-muted-foreground">
              {overview
                ? `${overview.bill_count} ${
                    overview.bill_count === 1 ? "order" : "orders"
                  } captured${
                    authStatus?.last_synced
                      ? ` · Gmail synced ${formatRelativeTime(authStatus.last_synced)}`
                      : ""
                  }`
                : "Dissect every rupee spent across food, rides, quick commerce, and events"}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <MonthPicker
              selectedMonth={selectedMonth}
              onSelectMonth={handleSelectMonth}
              availableMonths={monthlyTimeline?.points}
              disabled={isMonthlyTimelineLoading && !monthlyTimeline}
            />

            <DetailCoverageBadge
              coverage={overview?.detail_coverage}
              isLoading={isOverviewLoading}
              active={needsAttentionOnly}
              onClick={() => handleToggleNeedsAttention()}
            />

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
              className="h-8 gap-1.5"
            >
              <Upload className="h-3.5 w-3.5" />
              <span>{isUploadingPdf ? "Uploading…" : "Upload PDF"}</span>
            </Button>
          </div>
        </div>

        {/* Backend / DB outage banner */}
        {(healthError || (health && health.db !== "connected") || overviewError) && (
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
                  {overviewError
                    ? getApiErrorMessage(
                        overviewError,
                        "Start MongoDB and FastAPI to view live spending analytics."
                      )
                    : "Start your MongoDB service and FastAPI backend, then retry."}
                </p>
              </div>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                void mutateHealth();
                void mutateGlobal(isBillsCacheKey);
              }}
            >
              Retry Connection
            </Button>
          </div>
        )}

        {/* Primary Spending KPI Row */}
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <KPICard
            label="Total spend"
            value={formatINR(overview?.total_spend ?? 0)}
            trend={spendTrend.trend}
            trendDirection={spendTrend.direction}
            subtitle={
              overview && overview.total_discounts > 0
                ? `${formatINR(overview.total_discounts)} discounts saved`
                : periodDisplayTitle
            }
            icon={<IndianRupee className="h-4 w-4" />}
            isLoading={isOverviewLoading}
            onClick={() => scrollToSection("spend-by-vertical")}
          />

          <KPICard
            label="Fees & extras"
            value={formatINR(overview?.total_hidden_fees ?? 0)}
            valueClassName="text-amber-700 dark:text-amber-400"
            trend={feeTrend.trend}
            trendDirection={feeTrend.direction}
            subtitle={
              overview
                ? `${feePctOfSpend}% of spend · ${formatINR(overview.total_taxes)} taxes`
                : "Delivery, platform, surge & more"
            }
            icon={<Percent className="h-4 w-4" />}
            isLoading={isOverviewLoading}
            href={isRouteReady("/hidden-costs") ? "/hidden-costs" : undefined}
            onClick={
              isRouteReady("/hidden-costs")
                ? undefined
                : () => scrollToSection("insights-panel")
            }
          />

          <KPICard
            label="Orders"
            value={overview?.bill_count ?? 0}
            trend={ordersTrend.trend}
            trendDirection={ordersTrend.direction}
            subtitle={
              overview
                ? `${overview.by_vertical.length} verticals · ${overview.detail_coverage.full_count} full`
                : "Captured receipts"
            }
            icon={<ShoppingBag className="h-4 w-4" />}
            isLoading={isOverviewLoading}
            onClick={() => {
              handleClearBillFilters();
              scrollToSection("recent-bills");
            }}
          />

          <KPICard
            label="Avg per order"
            value={formatINR(overview?.avg_order_value ?? 0)}
            trend={avgTrend.trend}
            trendDirection={avgTrend.direction}
            subtitle={
              overview && overview.total_tips > 0
                ? `Incl. ${formatINR(overview.total_tips)} in tips`
                : "Average ticket value"
            }
            icon={<Calculator className="h-4 w-4" />}
            isLoading={isOverviewLoading}
            onClick={() => {
              setSortBy("total_paid");
              setPage(1);
              scrollToSection("recent-bills");
            }}
          />
        </div>

        {/* Contextual Gmail Onboarding / First-Sync Prompt */}
        {showGmailPrompt && <GmailConnectionCard compact />}

        {/* Spend by Vertical Horizontal Stacked Bar */}
        <SpendByVerticalBar
          buckets={overview?.by_vertical}
          totalSpend={overview?.total_spend ?? 0}
          selectedVertical={useVerticalFilter ? filterVertical : null}
          onSelectVertical={handleSelectVerticalFilter}
          isLoading={isOverviewLoading}
        />

        {/* Insights & Spend Timeline Strip */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <InsightsPanel
            overview={overview}
            feeStats={feeStats}
            isLoading={isOverviewLoading || isFeeStatsLoading}
            onSelectInsight={handleSelectInsight}
          />

          <SpendTimelineCard
            points={timelinePoints}
            granularity={monthBounds ? "day" : "month"}
            isLoading={isTimelineLoading}
            onSelectMonth={monthBounds ? undefined : handleSelectMonth}
          />
        </div>

        {/* Recent Orders List (Last 10 orders as BillCard + OrderDetailDrawer) */}
        <Card id="recent-bills">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2 text-base font-semibold">
                <Receipt className="h-4 w-4 text-muted-foreground" />
                <span>Recent orders</span>
                {billsData && (
                  <Badge
                    variant="secondary"
                    className="h-5 px-2 text-[11px] font-medium tabular-nums"
                  >
                    {billsData.total}
                  </Badge>
                )}
              </CardTitle>
              <CardDescription>
                Click any order to inspect itemized breakdowns, PDFs, fees, and
                ratings
              </CardDescription>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-lg border border-border bg-muted/40 p-0.5">
                <Button
                  type="button"
                  size="xs"
                  variant={sortBy === "order_date" ? "secondary" : "ghost"}
                  onClick={() => {
                    setSortBy("order_date");
                    setPage(1);
                  }}
                >
                  Latest
                </Button>
                <Button
                  type="button"
                  size="xs"
                  variant={sortBy === "total_paid" ? "secondary" : "ghost"}
                  onClick={() => {
                    setSortBy("total_paid");
                    setPage(1);
                  }}
                >
                  Highest ₹
                </Button>
              </div>

              <Button
                type="button"
                size="xs"
                variant={needsAttentionOnly ? "default" : "outline"}
                onClick={() => handleToggleNeedsAttention()}
                className="gap-1"
              >
                <Filter className="h-3 w-3" />
                <span>Needs attention</span>
              </Button>
            </div>
          </CardHeader>

          <Separator />

          <CardContent className="space-y-4 pt-4">
            {/* Vertical & Service Subsection Filter Bar */}
            <div className="flex flex-col gap-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    type="button"
                    size="xs"
                    variant={!useVerticalFilter ? "default" : "outline"}
                    onClick={() => handleSelectVerticalFilter(null)}
                  >
                    All Verticals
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
                        onClick={() =>
                          handleSelectVerticalFilter(isActive ? null : v.id)
                        }
                      >
                        {v.label}
                      </Button>
                    );
                  })}
                </div>

                {hasActiveOrderFilter && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="xs"
                    onClick={handleClearBillFilters}
                    className="gap-1 text-muted-foreground hover:text-foreground"
                  >
                    <X className="h-3 w-3" />
                    <span>Clear filters</span>
                  </Button>
                )}
              </div>

              {useVerticalFilter && (
                <ServiceSubsectionBar
                  vertical={filterVertical}
                  activeService={filterService ?? undefined}
                  onSelectService={handleSelectServiceFilter}
                />
              )}

              {needsAttentionOnly && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-2 text-xs text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                  <span>
                    Showing orders needing breakdown review (
                    <strong>Totals only</strong> or <strong>Needs check</strong>
                    ). Click an order to inspect or upload a PDF invoice.
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="xs"
                    onClick={() => handleToggleNeedsAttention(false)}
                    className="h-6 gap-1 px-2 text-amber-900 hover:bg-amber-100 dark:text-amber-200 dark:hover:bg-amber-900/50"
                  >
                    <span>Show all</span>
                    <X className="h-3 w-3" />
                  </Button>
                </div>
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
              <BillListSkeleton count={4} />
            ) : billsError ? (
              <p className="text-sm text-destructive">
                {getApiErrorMessage(
                  billsError,
                  "Unable to load captured orders from backend."
                )}
              </p>
            ) : !billsData || billsData.items.length === 0 ? (
              <EmptyState
                title={
                  needsAttentionOnly
                    ? "All captured orders have full breakdowns"
                    : monthBounds || useVerticalFilter
                      ? "No orders match this filter"
                      : "No orders captured yet"
                }
                description={
                  needsAttentionOnly
                    ? "Great — there are no totals-only or flagged orders needing review in this timeframe."
                    : monthBounds || useVerticalFilter
                      ? "Try switching back to All Time or clearing the vertical/service filter."
                      : "Connect Gmail in Settings and run a sync (or upload a PDF invoice) to populate your Overview dashboard."
                }
                actionLabel={
                  hasActiveOrderFilter
                    ? "Clear Filters"
                    : monthBounds
                      ? "View All Time"
                      : authStatus?.connected
                        ? "Upload PDF Invoice"
                        : "Connect Gmail"
                }
                actionHref={
                  hasActiveOrderFilter || monthBounds
                    ? undefined
                    : authStatus?.connected
                      ? undefined
                      : "/settings"
                }
                onAction={
                  hasActiveOrderFilter
                    ? handleClearBillFilters
                    : monthBounds
                      ? () => handleSelectMonth("all")
                      : authStatus?.connected
                        ? () => pdfInputRef.current?.click()
                        : undefined
                }
                secondaryActionLabel={
                  hasActiveOrderFilter && monthBounds ? "View All Time" : undefined
                }
                onSecondaryAction={
                  hasActiveOrderFilter && monthBounds
                    ? () => handleSelectMonth("all")
                    : undefined
                }
              />
            ) : (
              <div className="space-y-3">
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

                {(() => {
                  const totalPages = Math.max(
                    1,
                    Math.ceil(billsData.total / pageSize)
                  );
                  const startIdx =
                    billsData.total === 0 ? 0 : (page - 1) * pageSize + 1;
                  const endIdx = Math.min(
                    billsData.total,
                    startIdx + billsData.items.length - 1
                  );
                  return (
                    <div className="flex flex-col gap-2.5 border-t border-border/70 pt-3 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span>
                          Showing {startIdx}–{endIdx} of {billsData.total}{" "}
                          orders
                        </span>
                        <span className="text-muted-foreground/40">·</span>
                        <span>
                          Page total:{" "}
                          <strong className="font-semibold tabular-nums text-foreground">
                            {formatINR(
                              billsData.items.reduce(
                                (acc, b) => acc + b.total_paid,
                                0
                              ),
                              { showDecimals: true }
                            )}
                          </strong>
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <div className="flex items-center gap-1">
                          <span className="mr-0.5 text-[11px]">Show</span>
                          {PAGE_SIZE_OPTIONS.map((sizeOpt) => (
                            <Button
                              key={sizeOpt}
                              type="button"
                              size="xs"
                              variant={
                                pageSize === sizeOpt ? "secondary" : "ghost"
                              }
                              onClick={() => {
                                setPageSize(sizeOpt);
                                setPage(1);
                              }}
                              className="h-6 px-2 text-[11px]"
                            >
                              {sizeOpt}
                            </Button>
                          ))}
                        </div>

                        <div className="flex items-center gap-1">
                          <Button
                            type="button"
                            variant="outline"
                            size="xs"
                            disabled={page <= 1}
                            onClick={() => setPage((p) => Math.max(1, p - 1))}
                            aria-label="Previous page"
                            className="h-7 gap-1 px-2"
                          >
                            <ChevronLeft className="h-3.5 w-3.5" />
                            <span>Prev</span>
                          </Button>
                          <span className="px-1.5 text-[11px] font-medium tabular-nums text-foreground">
                            Page {page} of {totalPages}
                          </span>
                          <Button
                            type="button"
                            variant="outline"
                            size="xs"
                            disabled={!billsData.has_more && page >= totalPages}
                            onClick={() =>
                              setPage((p) => Math.min(totalPages, p + 1))
                            }
                            aria-label="Next page"
                            className="h-7 gap-1 px-2"
                          >
                            <span>Next</span>
                            <ChevronRight className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </div>
                    </div>
                  );
                })()}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Live Platform Status Strip (from GET /api/status, linking to /status) */}
        <LiveSystemPulse
          health={health}
          authStatus={authStatus}
          systemStatus={systemStatus}
          isHealthLoading={isHealthLoading}
          isAuthLoading={isAuthLoading}
          isStatusLoading={isStatusLoading}
          healthError={healthError}
        />
      </div>

      <OrderDetailDrawer
        billId={selectedBillId}
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
      />
    </AppShell>
  );
}
