"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { useSearchParams } from "next/navigation";
import {
  Car,
  CheckCircle2,
  Filter,
  Flame,
  Gauge,
  IndianRupee,
  Receipt,
  Search,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { useSWRConfig } from "swr";

import {
  BillCard,
  BillsPaginationBar,
  OrderDetailDrawer,
} from "@/components/bills";
import {
  BackendStatusBanner,
  BillListSkeleton,
  DetailCoverageBadge,
  EmptyState,
  KPICard,
  MonthPicker,
  SpendTimelineCard,
} from "@/components/dashboard";
import { AppShell, ServiceSubsectionBar } from "@/components/layout";
import { FeaturedRideCard } from "@/components/rides/FeaturedRideCard";
import {
  FrequentRoutesCard,
  type SelectedRouteFilter,
} from "@/components/rides/FrequentRoutesCard";
import { RidesBreakdownCard } from "@/components/rides/RidesBreakdownCard";
import { RidesCostByHourCard } from "@/components/rides/RidesCostByHourCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import {
  SYSTEM_STATUS_SWR_KEY,
  isBillsCacheKey,
  useAuthStatus,
  useBills,
  useHealth,
  useTimelineStats,
  useVerticalStats,
} from "@/hooks";
import { getApiErrorMessage, uploadBillPdf } from "@/lib/api";
import { VERTICAL_META, getServiceMeta } from "@/lib/constants";
import {
  computeMoMTrend,
  formatDurationMinutes,
  formatINR,
  formatMonthLabel,
  formatRelativeTime,
  getLocalTimezoneOffsetMinutes,
  getMonthDateBounds,
  isValidMonthKey,
  scrollToSection,
  shiftMonthKey,
} from "@/lib/utils";
import type { ServiceName } from "@/types";

const NOOP_SUBSCRIBE = () => () => {};
const getServerTzOffset = () => 330;

interface UrlRidesPayload {
  month: string | null;
  vehicle: string | null;
  route: SelectedRouteFilter | null;
  surgeOnly: boolean;
  attention: boolean;
}

function UrlRidesSync({
  onApplyUrlState,
}: {
  onApplyUrlState: (payload: UrlRidesPayload) => void;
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
    const rawVehicle = searchParams.get("vehicle");
    const rawPickup = searchParams.get("pickup");
    const rawDrop = searchParams.get("drop");
    const rawSurge = searchParams.get("surge");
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
    const parsedVehicle =
      rawVehicle && rawVehicle.trim().length > 0 ? rawVehicle.trim() : null;
    const parsedPickup =
      rawPickup && rawPickup.trim().length > 0 ? rawPickup.trim() : null;
    const parsedDrop =
      rawDrop && rawDrop.trim().length > 0 ? rawDrop.trim() : null;
    const parsedRoute =
      parsedPickup && parsedDrop
        ? { pickup: parsedPickup, drop: parsedDrop }
        : null;
    const parsedSurge = rawSurge === "1" || rawSurge === "true";
    const parsedAttention = rawAttention === "1" || rawAttention === "true";

    if (
      previousQuery !== null ||
      parsedMonth !== null ||
      parsedVehicle !== null ||
      parsedRoute !== null ||
      parsedSurge ||
      parsedAttention
    ) {
      onApplyUrlState({
        month: parsedMonth,
        vehicle: parsedVehicle,
        route: parsedRoute,
        surgeOnly: parsedSurge,
        attention: parsedAttention,
      });
    }
  }, [queryKey, searchParams, onApplyUrlState]);

  return null;
}

interface RidesDashboardViewProps {
  activeService?: ServiceName;
}

export function RidesDashboardView({ activeService }: RidesDashboardViewProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const serviceMeta = activeService ? getServiceMeta(activeService) : undefined;
  const ridesMeta = VERTICAL_META.rides;
  const accentColor = serviceMeta?.color ?? ridesMeta.color;
  const chartBaseColor = activeService === "uber" ? "#334155" : ridesMeta.color;
  const timelineFeesColor = activeService === "uber" ? "#C2410C" : "#DC2626";
  const basePath = activeService ? `/rides/${activeService}` : "/rides";

  const [selectedMonth, setSelectedMonth] = useState<string>("all");
  const tzOffsetMinutes = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getLocalTimezoneOffsetMinutes,
    getServerTzOffset
  );

  const [selectedVehicle, setSelectedVehicle] = useState<string | null>(null);
  const [selectedRoute, setSelectedRoute] =
    useState<SelectedRouteFilter | null>(null);
  const [surgeOnly, setSurgeOnly] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [needsAttentionOnly, setNeedsAttentionOnly] = useState(false);
  const [sortBy, setSortBy] = useState<"order_date" | "total_paid">(
    "order_date"
  );

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(10);

  const [previewedBillId, setPreviewedBillId] = useState<string | null>(null);
  const [drawerBillId, setDrawerBillId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const [isUploadingPdf, setIsUploadingPdf] = useState(false);
  const [uploadNotice, setUploadNotice] = useState("");
  const [uploadError, setUploadError] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
    }, 220);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const syncBrowserUrl = useCallback(
    (next: {
      month: string;
      vehicle: string | null;
      route: SelectedRouteFilter | null;
      surgeOnly: boolean;
      attention: boolean;
    }) => {
      if (typeof window === "undefined") {
        return;
      }
      const params = new URLSearchParams();
      if (next.month !== "all") {
        params.set("month", next.month);
      }
      if (next.vehicle) {
        params.set("vehicle", next.vehicle);
      }
      if (next.route) {
        params.set("pickup", next.route.pickup);
        params.set("drop", next.route.drop);
      }
      if (next.surgeOnly) {
        params.set("surge", "1");
      }
      if (next.attention) {
        params.set("attention", "1");
      }
      const qs = params.toString();
      window.history.replaceState(
        null,
        "",
        qs ? `${basePath}?${qs}` : basePath
      );
    },
    [basePath]
  );

  const handleApplyUrlState = useCallback((payload: UrlRidesPayload) => {
    if (payload.month !== null) {
      setSelectedMonth(payload.month);
    }
    setSelectedVehicle(payload.vehicle);
    setSelectedRoute(payload.route);
    setSurgeOnly(payload.surgeOnly);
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
    error: healthError,
    mutate: mutateHealth,
  } = useHealth();
  const { data: authStatus } = useAuthStatus();

  const {
    data: ridesStats,
    isLoading: isStatsLoading,
    error: statsError,
  } = useVerticalStats("rides", {
    service: activeService,
    ...statsDateParams,
    merchants_limit: 12,
    items_limit: 12,
    tz_offset_minutes: tzOffsetMinutes,
  });

  const { data: prevRidesStats } = useVerticalStats(
    prevMonthBounds ? "rides" : null,
    prevMonthBounds
      ? {
          service: activeService,
          date_from: prevMonthBounds.dateFrom,
          date_to: prevMonthBounds.dateTo,
          merchants_limit: 5,
          items_limit: 5,
          tz_offset_minutes: tzOffsetMinutes,
        }
      : null
  );

  const { data: monthlyTimeline, isLoading: isMonthlyTimelineLoading } =
    useTimelineStats({
      vertical: "rides",
      service: activeService,
      granularity: "month",
      tz_offset_minutes: tzOffsetMinutes,
    });

  const { data: dailyTimeline, isLoading: isDailyTimelineLoading } =
    useTimelineStats(
      monthBounds
        ? {
            vertical: "rides",
            service: activeService,
            granularity: "day",
            date_from: monthBounds.dateFrom,
            date_to: monthBounds.dateTo,
            tz_offset_minutes: tzOffsetMinutes,
          }
        : null
    );

  const effectiveSearch = debouncedSearch || undefined;

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills({
    vertical: "rides",
    service: activeService,
    ...(monthBounds
      ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
      : {}),
    ...(selectedVehicle ? { vehicle_type: selectedVehicle } : {}),
    ...(selectedRoute
      ? { pickup: selectedRoute.pickup, drop: selectedRoute.drop }
      : {}),
    ...(surgeOnly ? { has_surge: true } : {}),
    ...(needsAttentionOnly
      ? { detail_level: "totals_only,parsed_needs_check" }
      : {}),
    ...(effectiveSearch ? { search: effectiveSearch } : {}),
    page,
    limit: pageSize,
    sort_by: sortBy,
    sort_desc: true,
  });

  const handleSelectMonth = (nextMonth: string) => {
    setSelectedMonth(nextMonth);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: nextMonth,
      vehicle: selectedVehicle,
      route: selectedRoute,
      surgeOnly,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectVehicle = (vehicleType: string | null) => {
    setSelectedVehicle(vehicleType);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vehicle: vehicleType,
      route: selectedRoute,
      surgeOnly,
      attention: needsAttentionOnly,
    });
    if (vehicleType) {
      scrollToSection("rides-history");
    }
  };

  const handleSelectRoute = (route: SelectedRouteFilter | null) => {
    setSelectedRoute(route);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vehicle: selectedVehicle,
      route,
      surgeOnly,
      attention: needsAttentionOnly,
    });
    if (route) {
      scrollToSection("rides-history");
    }
  };

  const handleToggleSurgeOnly = (forceState?: boolean) => {
    const nextState =
      typeof forceState === "boolean" ? forceState : !surgeOnly;
    setSurgeOnly(nextState);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vehicle: selectedVehicle,
      route: selectedRoute,
      surgeOnly: nextState,
      attention: needsAttentionOnly,
    });
    if (nextState) {
      scrollToSection("rides-history");
    }
  };

  const handleToggleNeedsAttention = (forceState?: boolean) => {
    const nextState =
      typeof forceState === "boolean" ? forceState : !needsAttentionOnly;
    setNeedsAttentionOnly(nextState);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vehicle: selectedVehicle,
      route: selectedRoute,
      surgeOnly,
      attention: nextState,
    });
    if (nextState) {
      scrollToSection("rides-history");
    }
  };

  const handleClearRideFilters = () => {
    setSelectedVehicle(null);
    setSelectedRoute(null);
    setSurgeOnly(false);
    setSearchInput("");
    setDebouncedSearch("");
    setNeedsAttentionOnly(false);
    setSortBy("order_date");
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      vehicle: null,
      route: null,
      surgeOnly: false,
      attention: false,
    });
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
        setPreviewedBillId(result.bill.id);
        setDrawerBillId(result.bill.id);
        setDrawerOpen(true);
      }
    } catch (err) {
      setUploadError(getApiErrorMessage(err, "Failed to parse uploaded PDF."));
    } finally {
      setIsUploadingPdf(false);
    }
  };

  const periodDisplayTitle = monthBounds ? monthBounds.label : "All Time";
  const ridesInsights = ridesStats?.rides_insights;
  const prevRidesInsights = prevRidesStats?.rides_insights;
  const frequentRoutes = ridesInsights?.frequent_routes ?? [];
  const vehicleCount = ridesInsights?.vehicle_breakdown.length ?? 0;
  const totalRideDuration = formatDurationMinutes(
    ridesInsights?.total_duration_minutes
  );

  const spendTrend = computeMoMTrend(
    ridesStats?.total_spend,
    prevRidesStats?.total_spend,
    prevMonthShort
  );
  const ridesCountTrend = computeMoMTrend(
    ridesStats?.bill_count,
    prevRidesStats?.bill_count,
    prevMonthShort
  );
  const costPerKmTrend = computeMoMTrend(
    ridesInsights?.avg_cost_per_km ?? undefined,
    prevRidesInsights?.avg_cost_per_km ?? undefined,
    prevMonthShort
  );
  const surgeTrend = computeMoMTrend(
    ridesInsights?.total_surge_fee,
    prevRidesInsights?.total_surge_fee,
    prevMonthShort
  );

  const hasActiveRideFilters = Boolean(
    selectedVehicle ||
      selectedRoute ||
      surgeOnly ||
      debouncedSearch ||
      needsAttentionOnly ||
      sortBy !== "order_date"
  );

  const timelinePoints = monthBounds
    ? (dailyTimeline?.points ?? [])
    : (monthlyTimeline?.points ?? []);
  const isTimelineLoading = monthBounds
    ? isDailyTimelineLoading
    : isMonthlyTimelineLoading;

  const pageTitle = serviceMeta ? `Rides · ${serviceMeta.label}` : "Rides";
  const pageSubtitle = serviceMeta
    ? `${serviceMeta.label} trip analytics, cost per km, surge & frequent routes`
    : "Uber (active) · Rapido (Soon)";
  const scopeLabel = serviceMeta ? serviceMeta.label : "All Rides";

  const showEmptyRidesDashboard =
    !isStatsLoading && !statsError && ridesStats?.bill_count === 0;

  return (
    <AppShell title={pageTitle} subtitle={pageSubtitle}>
      <div className="space-y-6">
        <Suspense fallback={null}>
          <UrlRidesSync onApplyUrlState={handleApplyUrlState} />
        </Suspense>

        {/* Service Subsection Bar: All Rides | Uber | Rapido [Soon] */}
        <ServiceSubsectionBar
          vertical="rides"
          activeService={activeService}
        />

        {/* Rides Toolbar: Period summary, MonthPicker, Detail coverage, Upload PDF */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-foreground">
              {scopeLabel} · {periodDisplayTitle}
            </h2>
            <p className="text-xs text-muted-foreground">
              {ridesStats
                ? `${ridesStats.bill_count} ${
                    ridesStats.bill_count === 1 ? "ride" : "rides"
                  } captured${
                    ridesInsights && ridesInsights.total_distance_km > 0
                      ? ` · ${ridesInsights.total_distance_km.toFixed(1)} km`
                      : ""
                  }${totalRideDuration ? ` · ${totalRideDuration} in rides` : ""}${
                    frequentRoutes.length > 0
                      ? ` across ${frequentRoutes.length} ${
                          frequentRoutes.length === 1 ? "route" : "routes"
                        }`
                      : ""
                  }${
                    authStatus?.last_synced
                      ? ` · Gmail synced ${formatRelativeTime(authStatus.last_synced)}`
                      : ""
                  }`
                : "Track cost per km, pickup/drop routes, license plates, surge fees, and driver ratings"}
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
              coverage={ridesStats?.detail_coverage}
              isLoading={isStatsLoading}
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

        {/* Backend / DB Outage Banner */}
        <BackendStatusBanner
          health={health}
          healthError={healthError}
          apiError={statsError}
          fallbackMessage="Start MongoDB and FastAPI to view Rides analytics."
          onRetry={() => {
            void mutateHealth();
            void mutateGlobal(isBillsCacheKey);
          }}
        />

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

        {/* Rides KPI Row: Ride spend, Rides, Cost/km, Surge extra */}
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <KPICard
            label="Ride spend"
            value={formatINR(ridesStats?.total_spend ?? 0)}
            accentColor={accentColor}
            trend={spendTrend.trend}
            trendDirection={spendTrend.direction}
            subtitle={
              ridesStats
                ? `Avg ${formatINR(ridesStats.avg_order_value)} · ${formatINR(
                    ridesStats.total_hidden_fees
                  )} fees`
                : "Total ride spend"
            }
            icon={<IndianRupee className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("rides-cost-split")}
          />

          <KPICard
            label="Rides"
            value={ridesStats?.bill_count ?? 0}
            trend={ridesCountTrend.trend}
            trendDirection={ridesCountTrend.direction}
            subtitle={
              ridesStats
                ? ridesInsights && ridesInsights.total_distance_km > 0
                  ? `${ridesInsights.total_distance_km.toFixed(1)} km${
                      totalRideDuration ? ` · ${totalRideDuration}` : ""
                    }`
                  : `${ridesStats.detail_coverage.full_count} full · ${vehicleCount} ${
                      vehicleCount === 1 ? "type" : "types"
                    }`
                : "Captured trips"
            }
            icon={<Car className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => {
              handleClearRideFilters();
              scrollToSection("rides-history");
            }}
          />

          <KPICard
            label="Cost/km"
            value={
              ridesInsights?.avg_cost_per_km !== null &&
              ridesInsights?.avg_cost_per_km !== undefined
                ? `${formatINR(ridesInsights.avg_cost_per_km, {
                    showDecimals: ridesInsights.avg_cost_per_km < 100,
                  })}/km`
                : "—"
            }
            trend={costPerKmTrend.trend}
            trendDirection={costPerKmTrend.direction}
            subtitle={
              ridesInsights && ridesInsights.rides_with_distance_count > 0
                ? `${ridesInsights.rides_with_distance_count}/${
                    ridesStats?.bill_count ?? 0
                  } rides · ${
                    ridesInsights.avg_distance_km !== null &&
                    ridesInsights.avg_distance_km !== undefined
                      ? `${ridesInsights.avg_distance_km.toFixed(1)} km avg`
                      : "km tracked"
                  }`
                : "Distance not captured yet"
            }
            icon={<Gauge className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("rides-hourly")}
          />

          <KPICard
            label="Surge extra"
            value={formatINR(ridesInsights?.total_surge_fee ?? 0)}
            valueClassName="text-amber-700 dark:text-amber-400"
            trend={surgeTrend.trend}
            trendDirection={surgeTrend.direction}
            subtitle={
              ridesStats && ridesStats.bill_count > 0
                ? `${ridesInsights?.surge_rides_count ?? 0}/${
                    ridesStats.bill_count
                  } rides (${Math.round(ridesInsights?.surge_rides_pct ?? 0)}%)`
                : "Dynamic & high-demand pricing"
            }
            icon={<Flame className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => handleToggleSurgeOnly(true)}
          />
        </div>

        {showEmptyRidesDashboard ? (
          <EmptyState
            title={
              monthBounds
                ? `No ${scopeLabel} trips in ${monthBounds.label}`
                : `No ${scopeLabel} trips captured yet`
            }
            description={
              monthBounds
                ? "Switch back to All Time or pick another month with recorded rides."
                : "Connect Gmail in Settings to sync your Uber trip receipts automatically, or upload an Uber PDF invoice."
            }
            actionLabel={
              monthBounds
                ? "View All Time"
                : authStatus?.connected
                  ? "Upload Ride PDF"
                  : "Connect Gmail"
            }
            actionHref={
              monthBounds
                ? undefined
                : authStatus?.connected
                  ? undefined
                  : "/settings"
            }
            onAction={
              monthBounds
                ? () => handleSelectMonth("all")
                : authStatus?.connected
                  ? () => pdfInputRef.current?.click()
                  : undefined
            }
            secondaryActionLabel={monthBounds ? "Upload Ride PDF" : "All Overview"}
            secondaryActionHref={monthBounds ? undefined : "/"}
            onSecondaryAction={
              monthBounds ? () => pdfInputRef.current?.click() : undefined
            }
          />
        ) : (
          <>
            {/* Band 2: Cost per km by hour | Featured Trip Spotlight */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <RidesCostByHourCard
                hourlyStats={ridesInsights?.cost_per_km_by_hour}
                barColor={chartBaseColor}
                isLoading={isStatsLoading}
              />

              <FeaturedRideCard
                bills={billsData?.items}
                selectedBillId={previewedBillId}
                onSelectBillId={setPreviewedBillId}
                onOpenDrawer={(id) => {
                  setDrawerBillId(id);
                  setDrawerOpen(true);
                }}
                isLoadingList={isBillsLoading}
              />
            </div>

            {/* Band 3: Frequent routes | Where your money went & Ride types */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <FrequentRoutesCard
                routes={frequentRoutes}
                selectedRoute={selectedRoute}
                onSelectRoute={handleSelectRoute}
                accentColor={chartBaseColor}
                isLoading={isStatsLoading}
              />

              <RidesBreakdownCard
                costSplit={ridesStats?.cost_split}
                ridesInsights={ridesInsights}
                totalRides={ridesStats?.bill_count ?? 0}
                totalDiscounts={ridesStats?.total_discounts ?? 0}
                totalHiddenFees={ridesStats?.total_hidden_fees ?? 0}
                netFeeImpact={ridesStats?.net_fee_impact ?? 0}
                selectedVehicle={selectedVehicle}
                onSelectVehicle={handleSelectVehicle}
                baseColor={chartBaseColor}
                isLoading={isStatsLoading}
              />
            </div>

            {/* Band 4: Rides spend trend */}
            <SpendTimelineCard
              points={timelinePoints}
              granularity={monthBounds ? "day" : "month"}
              isLoading={isTimelineLoading}
              onSelectMonth={monthBounds ? undefined : handleSelectMonth}
              title={
                monthBounds
                  ? `Daily ${scopeLabel.toLowerCase()} spend`
                  : `${scopeLabel} spend trend`
              }
              description={
                monthBounds
                  ? "Daily ride spend vs surge & extra fees for the selected month"
                  : "Monthly ride spend vs extra fees — click a bar to drill into that month"
              }
              primaryColor={chartBaseColor}
              feesColor={timelineFeesColor}
              primaryLabel="Fare & taxes"
              emptyMessage="No ride timeline data recorded for this timeframe yet."
            />

            {/* Band 4: Paginated Ride History */}
            <Card id="rides-history">
              <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base font-semibold">
                    <Receipt className="h-4 w-4 text-muted-foreground" />
                    <span>Ride history</span>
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
                    Click any trip to inspect pickup/drop route, fare items,
                    surge, PDFs, and ratings
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative w-full sm:w-56">
                    <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={searchInput}
                      onChange={(e) => {
                        setSearchInput(e.target.value);
                        setPage(1);
                      }}
                      placeholder="Search route, plate, driver, vehicle…"
                      aria-label="Search ride history"
                      className="h-8 pl-8 pr-7 text-xs"
                    />
                    {searchInput && (
                      <button
                        type="button"
                        onClick={() => {
                          setSearchInput("");
                          setDebouncedSearch("");
                          setPage(1);
                        }}
                        aria-label="Clear search"
                        className="absolute top-1/2 right-2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>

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
                    variant={surgeOnly ? "default" : "outline"}
                    onClick={() => handleToggleSurgeOnly()}
                    className="h-8 gap-1"
                  >
                    <Flame className="h-3 w-3" />
                    <span>Surge only</span>
                  </Button>

                  <Button
                    type="button"
                    size="xs"
                    variant={needsAttentionOnly ? "default" : "outline"}
                    onClick={() => handleToggleNeedsAttention()}
                    className="h-8 gap-1"
                  >
                    <Filter className="h-3 w-3" />
                    <span>Needs attention</span>
                  </Button>
                </div>
              </CardHeader>

              <Separator />

              <CardContent className="space-y-4 pt-4">
                {hasActiveRideFilters && (
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedVehicle && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectVehicle(null)}
                        className="gap-1"
                      >
                        <span>Vehicle: {selectedVehicle}</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {selectedRoute && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectRoute(null)}
                        className="gap-1"
                      >
                        <span className="max-w-[240px] truncate">
                          Route: {selectedRoute.pickup} → {selectedRoute.drop}
                        </span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {surgeOnly && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleToggleSurgeOnly(false)}
                        className="gap-1"
                      >
                        <span>Surge only</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {needsAttentionOnly && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleToggleNeedsAttention(false)}
                        className="gap-1"
                      >
                        <span>Needs attention</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    <Button
                      type="button"
                      variant="ghost"
                      size="xs"
                      onClick={handleClearRideFilters}
                      className="text-muted-foreground hover:text-foreground"
                    >
                      Clear all filters
                    </Button>
                  </div>
                )}

                {isBillsLoading ? (
                  <BillListSkeleton count={4} />
                ) : billsError ? (
                  <p className="text-sm text-destructive">
                    {getApiErrorMessage(
                      billsError,
                      "Unable to load ride history from backend."
                    )}
                  </p>
                ) : !billsData || billsData.items.length === 0 ? (
                  <EmptyState
                    title={
                      needsAttentionOnly
                        ? "All rides have full breakdowns"
                        : surgeOnly
                          ? "No surge-priced rides in this view"
                          : "No rides match this filter"
                    }
                    description={
                      needsAttentionOnly
                        ? "There are no totals-only or flagged rides in this timeframe."
                        : surgeOnly
                          ? "None of the captured rides in this timeframe recorded surge pricing."
                          : "Try clearing the route, vehicle, search, or month filter."
                    }
                    actionLabel={
                      hasActiveRideFilters ? "Clear Filters" : "View All Time"
                    }
                    onAction={
                      hasActiveRideFilters
                        ? handleClearRideFilters
                        : () => handleSelectMonth("all")
                    }
                  />
                ) : (
                  <div className="space-y-3">
                    {billsData.items.map((bill) => (
                      <BillCard
                        key={bill.id}
                        bill={bill}
                        selected={
                          (drawerOpen && drawerBillId === bill.id) ||
                          previewedBillId === bill.id
                        }
                        onSelect={(item) => {
                          setPreviewedBillId(item.id);
                          setDrawerBillId(item.id);
                          setDrawerOpen(true);
                        }}
                      />
                    ))}

                    <BillsPaginationBar
                      items={billsData.items}
                      total={billsData.total}
                      page={page}
                      pageSize={pageSize}
                      hasMore={billsData.has_more}
                      onPageChange={setPage}
                      onPageSizeChange={(nextSize) => {
                        setPageSize(nextSize);
                        setPage(1);
                      }}
                    />
                  </div>
                )}
              </CardContent>
            </Card>
          </>
        )}
      </div>

      <OrderDetailDrawer
        billId={drawerBillId}
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
      />
    </AppShell>
  );
}
