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
  AlertTriangle,
  CheckCircle2,
  CircleDollarSign,
  Filter,
  IndianRupee,
  Percent,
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
} from "@/components/dashboard";
import { BiggestOffendersCard } from "@/components/hidden-costs/BiggestOffendersCard";
import { DiscountRealityCard } from "@/components/hidden-costs/DiscountRealityCard";
import { FeeByAppCard } from "@/components/hidden-costs/FeeByAppCard";
import { FeeByTypeCard } from "@/components/hidden-costs/FeeByTypeCard";
import { MonthlyFeeTrendCard } from "@/components/hidden-costs/MonthlyFeeTrendCard";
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
import { Input } from "@/components/ui/input";
import {
  SYSTEM_STATUS_SWR_KEY,
  isBillsCacheKey,
  useAuthStatus,
  useBills,
  useFeeStats,
  useHealth,
  useOverviewStats,
} from "@/hooks";
import { getApiErrorMessage, uploadBillPdf } from "@/lib/api";
import { getHiddenFeeMeta, getServiceMeta } from "@/lib/constants";
import {
  cn,
  computeMoMTrend,
  formatINR,
  formatMonthLabel,
  formatRelativeTime,
  getLocalTimezoneOffsetMinutes,
  getMonthDateBounds,
  isValidMonthKey,
  scrollToSection,
  shiftMonthKey,
} from "@/lib/utils";

const NOOP_SUBSCRIBE = () => () => {};
const getServerTzOffset = () => 330;
const ALLOWED_THRESHOLDS = new Set([15, 25, 35]);

type OrderSortOption = "latest" | "highest";

interface UrlHiddenCostsPayload {
  month: string | null;
  feeType: string | null;
  service: string | null;
  threshold: number | null;
  attention: boolean;
}

function UrlHiddenCostsSync({
  onApplyUrlState,
}: {
  onApplyUrlState: (payload: UrlHiddenCostsPayload) => void;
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
    const rawFeeType = searchParams.get("fee_type");
    const rawService = searchParams.get("service");
    const rawThreshold = searchParams.get("threshold");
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
    const parsedFeeType =
      rawFeeType && rawFeeType.trim().length > 0
        ? rawFeeType.trim().toLowerCase().replaceAll("-", "_")
        : null;
    const parsedService =
      rawService && rawService.trim().length > 0
        ? rawService.trim().toLowerCase()
        : null;
    const thresholdNum = rawThreshold ? Number(rawThreshold) : NaN;
    const parsedThreshold = ALLOWED_THRESHOLDS.has(thresholdNum)
      ? thresholdNum
      : null;
    const parsedAttention = rawAttention === "1" || rawAttention === "true";

    if (
      previousQuery !== null ||
      parsedMonth !== null ||
      parsedFeeType !== null ||
      parsedService !== null ||
      parsedThreshold !== null ||
      parsedAttention
    ) {
      onApplyUrlState({
        month: parsedMonth,
        feeType: parsedFeeType,
        service: parsedService,
        threshold: parsedThreshold,
        attention: parsedAttention,
      });
    }
  }, [queryKey, searchParams, onApplyUrlState]);

  return null;
}

export function HiddenCostsDashboardView() {
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedMonth, setSelectedMonth] = useState<string>("all");
  const tzOffsetMinutes = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getLocalTimezoneOffsetMinutes,
    getServerTzOffset
  );

  const [selectedFeeType, setSelectedFeeType] = useState<string | null>(null);
  const [selectedService, setSelectedService] = useState<string | null>(null);
  const [thresholdPct, setThresholdPct] = useState<number>(25);
  const [expandedOffendersLimit, setExpandedOffendersLimit] = useState(false);
  const [includeZeroFeeOrders, setIncludeZeroFeeOrders] = useState(false);
  const [needsAttentionOnly, setNeedsAttentionOnly] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [sortOption, setSortOption] = useState<OrderSortOption>("latest");

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(10);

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
      feeType: string | null;
      service: string | null;
      threshold: number;
      attention: boolean;
    }) => {
      if (typeof window === "undefined") {
        return;
      }
      const params = new URLSearchParams();
      if (next.month !== "all") {
        params.set("month", next.month);
      }
      if (next.feeType) {
        params.set("fee_type", next.feeType);
      }
      if (next.service) {
        params.set("service", next.service);
      }
      if (next.threshold !== 25) {
        params.set("threshold", String(next.threshold));
      }
      if (next.attention) {
        params.set("attention", "1");
      }
      const qs = params.toString();
      window.history.replaceState(
        null,
        "",
        qs ? `/hidden-costs?${qs}` : "/hidden-costs"
      );
    },
    []
  );

  const handleApplyUrlState = useCallback((payload: UrlHiddenCostsPayload) => {
    if (payload.month !== null) {
      setSelectedMonth(payload.month);
    }
    setSelectedFeeType(payload.feeType);
    setSelectedService(payload.service);
    if (payload.threshold !== null) {
      setThresholdPct(payload.threshold);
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

  const offendersLimit = expandedOffendersLimit ? 50 : 10;

  const {
    data: health,
    error: healthError,
    mutate: mutateHealth,
  } = useHealth();
  const { data: authStatus } = useAuthStatus();

  const {
    data: feeStats,
    isLoading: isFeeStatsLoading,
    error: feeStatsError,
  } = useFeeStats({
    ...statsDateParams,
    offender_threshold_pct: thresholdPct,
    offenders_limit: offendersLimit,
    tz_offset_minutes: tzOffsetMinutes,
  });

  const { data: allTimeFeeStats, isLoading: isAllTimeFeesLoading } =
    useFeeStats(
      monthBounds
        ? {
            offender_threshold_pct: thresholdPct,
            offenders_limit: 1,
            tz_offset_minutes: tzOffsetMinutes,
          }
        : null
    );

  const { data: prevFeeStats } = useFeeStats(
    prevMonthBounds
      ? {
          date_from: prevMonthBounds.dateFrom,
          date_to: prevMonthBounds.dateTo,
          offender_threshold_pct: thresholdPct,
          offenders_limit: 1,
          tz_offset_minutes: tzOffsetMinutes,
        }
      : null
  );

  const { data: overviewStats, isLoading: isOverviewLoading } =
    useOverviewStats(statsDateParams);

  const effectiveFeeTypeFilter = selectedFeeType
    ? selectedFeeType
    : !includeZeroFeeOrders && !needsAttentionOnly
      ? "any"
      : undefined;

  const effectiveSearch = debouncedSearch || undefined;

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills({
    ...(monthBounds
      ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
      : {}),
    ...(effectiveFeeTypeFilter ? { fee_type: effectiveFeeTypeFilter } : {}),
    ...(selectedService ? { service: selectedService } : {}),
    ...(needsAttentionOnly
      ? { detail_level: "totals_only,parsed_needs_check" }
      : {}),
    ...(effectiveSearch ? { search: effectiveSearch } : {}),
    page,
    limit: pageSize,
    sort_by: sortOption === "highest" ? "total_paid" : "order_date",
    sort_desc: true,
  });

  const handleSelectMonth = (nextMonth: string) => {
    setSelectedMonth(nextMonth);
    setPage(1);
    syncBrowserUrl({
      month: nextMonth,
      feeType: selectedFeeType,
      service: selectedService,
      threshold: thresholdPct,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectFeeType = (feeType: string | null) => {
    setSelectedFeeType(feeType);
    if (feeType) {
      setIncludeZeroFeeOrders(false);
    }
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      feeType,
      service: selectedService,
      threshold: thresholdPct,
      attention: needsAttentionOnly,
    });
    if (feeType) {
      scrollToSection("hidden-costs-orders");
    }
  };

  const handleSelectService = (service: string | null) => {
    setSelectedService(service);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      feeType: selectedFeeType,
      service,
      threshold: thresholdPct,
      attention: needsAttentionOnly,
    });
    if (service) {
      scrollToSection("hidden-costs-orders");
    }
  };

  const handleChangeThreshold = (nextThreshold: number) => {
    setThresholdPct(nextThreshold);
    setExpandedOffendersLimit(false);
    syncBrowserUrl({
      month: selectedMonth,
      feeType: selectedFeeType,
      service: selectedService,
      threshold: nextThreshold,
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
      feeType: selectedFeeType,
      service: selectedService,
      threshold: thresholdPct,
      attention: nextState,
    });
    if (nextState) {
      scrollToSection("hidden-costs-orders");
    }
  };

  const handleClearFilters = () => {
    setSelectedFeeType(null);
    setSelectedService(null);
    setIncludeZeroFeeOrders(false);
    setNeedsAttentionOnly(false);
    setSearchInput("");
    setDebouncedSearch("");
    setSortOption("latest");
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      feeType: null,
      service: null,
      threshold: thresholdPct,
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
  const monthlyTrendPoints = monthBounds
    ? (allTimeFeeStats?.monthly_trend ?? [])
    : (feeStats?.monthly_trend ?? []);
  const isTrendLoading = monthBounds
    ? isAllTimeFeesLoading && !allTimeFeeStats
    : isFeeStatsLoading;

  const totalFees = feeStats?.total_hidden_fees ?? 0;
  const totalSpend = feeStats?.total_spend ?? 0;
  const billCount = feeStats?.bill_count ?? 0;
  const billsWithFeesCount = feeStats?.bills_with_fees_count ?? 0;
  const offendersTotalCount =
    feeStats?.offenders_total_count ?? feeStats?.biggest_offenders.length ?? 0;
  const feesPctOfSpend = feeStats?.hidden_fees_pct_of_spend ?? 0;
  const billsWithFeesPct =
    billCount > 0 ? Math.round((billsWithFeesCount / billCount) * 100) : 0;

  const feesTrend = computeMoMTrend(
    feeStats?.total_hidden_fees,
    prevFeeStats?.total_hidden_fees,
    prevMonthShort
  );
  const spendTrend = computeMoMTrend(
    feeStats?.total_spend,
    prevFeeStats?.total_spend,
    prevMonthShort
  );
  const offendersTrend = computeMoMTrend(
    feeStats?.offenders_total_count ?? feeStats?.biggest_offenders.length,
    prevFeeStats?.offenders_total_count ??
      prevFeeStats?.biggest_offenders.length,
    prevMonthShort
  );

  const hasActiveFilters = Boolean(
    selectedFeeType ||
      selectedService ||
      includeZeroFeeOrders ||
      needsAttentionOnly ||
      debouncedSearch ||
      sortOption !== "latest"
  );

  const showEmptyDashboard =
    !isFeeStatsLoading && !feeStatsError && feeStats?.bill_count === 0;

  const selectedFeeMeta = selectedFeeType
    ? getHiddenFeeMeta(selectedFeeType)
    : null;
  const selectedServiceMeta = selectedService
    ? getServiceMeta(selectedService)
    : null;

  return (
    <AppShell
      title="Hidden Costs"
      subtitle="Cross-app fee analysis, discount reality check & biggest offenders"
    >
      <div className="space-y-6">
        <Suspense fallback={null}>
          <UrlHiddenCostsSync onApplyUrlState={handleApplyUrlState} />
        </Suspense>

        {/* Hero row matching the Hidden Costs mockup: title left, big total right */}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="space-y-1">
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">
              Hidden costs · {periodDisplayTitle}
            </h2>
            <p className="text-xs text-muted-foreground tabular-nums">
              {feeStats
                ? `${feesPctOfSpend.toFixed(1)}% of ${formatINR(totalSpend)} spend across ${billCount} ${
                    billCount === 1 ? "order" : "orders"
                  }${
                    authStatus?.last_synced
                      ? ` · Gmail synced ${formatRelativeTime(authStatus.last_synced)}`
                      : ""
                  }`
                : "Delivery, surge, shipping, convenience, handling & platform fees across all apps"}
            </p>
          </div>

          <div className="sm:text-right">
            {isFeeStatsLoading ? (
              <div className="h-10 w-36 animate-pulse rounded-lg bg-muted sm:ml-auto" />
            ) : (
              <>
                <p className="text-3xl font-bold tracking-tight tabular-nums text-[#92400E] sm:text-4xl dark:text-amber-400">
                  {formatINR(totalFees)}
                </p>
                <div className="mt-1 flex flex-wrap items-center gap-2 sm:justify-end">
                  {feesTrend.trend && (
                    <Badge
                      variant="outline"
                      className={cn(
                        "h-5 px-1.5 py-0 text-[10px] font-medium tabular-nums",
                        feesTrend.direction === "up"
                          ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300"
                          : feesTrend.direction === "down"
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300"
                            : "text-muted-foreground"
                      )}
                    >
                      {feesTrend.trend}
                    </Badge>
                  )}
                  <span className="text-[11px] text-muted-foreground">
                    total hidden fees (excl. taxes &amp; tips)
                  </span>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Controls toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <MonthPicker
              selectedMonth={selectedMonth}
              onSelectMonth={handleSelectMonth}
              availableMonths={monthlyTrendPoints}
              disabled={isTrendLoading && monthlyTrendPoints.length === 0}
            />

            <DetailCoverageBadge
              coverage={overviewStats?.detail_coverage}
              isLoading={isOverviewLoading}
              active={needsAttentionOnly}
              onClick={() => handleToggleNeedsAttention()}
            />
          </div>

          <div className="flex items-center gap-2">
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
          apiError={feeStatsError}
          fallbackMessage="Start MongoDB and FastAPI to view cross-app hidden fee analytics."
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

        {/* KPI Row */}
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <KPICard
            label="Total spend"
            value={formatINR(totalSpend)}
            trend={spendTrend.trend}
            trendDirection={spendTrend.direction}
            subtitle={
              billCount > 0
                ? `${billCount} ${billCount === 1 ? "order" : "orders"} analyzed`
                : "No orders in period"
            }
            icon={<IndianRupee className="h-4 w-4" />}
            isLoading={isFeeStatsLoading}
            onClick={() => scrollToSection("hidden-costs-by-app")}
          />

          <KPICard
            label="Fee share of spend"
            value={`${feesPctOfSpend.toFixed(1)}%`}
            accentColor="#92400E"
            subtitle={
              feeStats
                ? `Avg ${formatINR(
                    billCount > 0 ? totalFees / billCount : 0
                  )} fee per order`
                : "Hidden fees ÷ total paid"
            }
            icon={<Percent className="h-4 w-4" />}
            isLoading={isFeeStatsLoading}
            onClick={() => scrollToSection("hidden-costs-by-type")}
          />

          <KPICard
            label="Orders with fees"
            value={billsWithFeesCount}
            subtitle={
              billCount > 0
                ? `${billsWithFeesPct}% of all orders (${billCount})`
                : "Orders carrying platform fees"
            }
            icon={<Receipt className="h-4 w-4" />}
            isLoading={isFeeStatsLoading}
            onClick={() => {
              setSelectedFeeType(null);
              setIncludeZeroFeeOrders(false);
              setNeedsAttentionOnly(false);
              setPage(1);
              scrollToSection("hidden-costs-orders");
            }}
          />

          <KPICard
            label={`Offenders (≥${thresholdPct}%)`}
            value={offendersTotalCount}
            valueClassName={
              offendersTotalCount > 0
                ? "text-amber-700 dark:text-amber-400"
                : undefined
            }
            trend={offendersTrend.trend}
            trendDirection={offendersTrend.direction}
            subtitle={`Orders with fees ≥${thresholdPct}% of bill`}
            icon={<AlertTriangle className="h-4 w-4" />}
            isLoading={isFeeStatsLoading}
            onClick={() => scrollToSection("biggest-offenders")}
          />
        </div>

        {showEmptyDashboard ? (
          <EmptyState
            title={
              monthBounds
                ? `No orders found in ${monthBounds.label}`
                : "No orders captured yet"
            }
            description={
              monthBounds
                ? "Switch back to All Time or pick another month to inspect hidden fees."
                : "Connect Gmail in Settings or upload invoice PDFs to dissect hidden platform, delivery, surge, and convenience fees across your apps."
            }
            actionLabel={
              monthBounds
                ? "View All Time"
                : authStatus?.connected
                  ? "Upload Invoice PDF"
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
            secondaryActionLabel={
              monthBounds ? "Upload Invoice PDF" : "All Overview"
            }
            secondaryActionHref={monthBounds ? undefined : "/"}
            onSecondaryAction={
              monthBounds ? () => pdfInputRef.current?.click() : undefined
            }
          />
        ) : (
          <>
            {/* Band 2: By fee type | By app (matches mockup top grid) */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <FeeByTypeCard
                items={feeStats?.by_fee_type ?? []}
                totalHiddenFees={totalFees}
                selectedFeeType={selectedFeeType}
                onSelectFeeType={handleSelectFeeType}
                isLoading={isFeeStatsLoading}
              />

              <FeeByAppCard
                services={feeStats?.by_service ?? []}
                selectedService={selectedService}
                onSelectService={handleSelectService}
                isLoading={isFeeStatsLoading}
              />
            </div>

            {/* Band 3: Discount reality check (matches mockup full-width band) */}
            <DiscountRealityCard
              discountReality={feeStats?.discount_reality}
              totalTaxes={feeStats?.total_taxes ?? 0}
              totalTips={feeStats?.total_tips ?? 0}
              isLoading={isFeeStatsLoading}
            />

            {/* Band 4: Monthly trends | Biggest offenders */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <MonthlyFeeTrendCard
                points={monthlyTrendPoints}
                selectedMonth={selectedMonth}
                onSelectMonth={handleSelectMonth}
                isLoading={isTrendLoading}
              />

              <BiggestOffendersCard
                offenders={feeStats?.biggest_offenders ?? []}
                totalCount={offendersTotalCount}
                thresholdPct={thresholdPct}
                onChangeThreshold={handleChangeThreshold}
                expandedLimit={expandedOffendersLimit}
                onToggleExpandLimit={() =>
                  setExpandedOffendersLimit((prev) => !prev)
                }
                selectedBillId={drawerBillId}
                onSelectBill={(billId) => {
                  setDrawerBillId(billId);
                  setDrawerOpen(true);
                }}
                isLoading={isFeeStatsLoading}
              />
            </div>

            {/* Band 5: Orders explorer */}
            <Card id="hidden-costs-orders">
              <CardHeader className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base font-semibold">
                    <CircleDollarSign className="h-4 w-4 text-muted-foreground" />
                    <span>
                      {selectedFeeMeta
                        ? `Orders with ${selectedFeeMeta.label.toLowerCase()}`
                        : includeZeroFeeOrders || needsAttentionOnly
                          ? "Matching orders"
                          : "Orders with fees"}
                    </span>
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
                    Click any order to inspect itemized fees, discounts, and
                    source PDFs in the drawer
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2 xl:shrink-0">
                  <div className="relative w-full sm:w-56">
                    <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={searchInput}
                      onChange={(e) => {
                        setSearchInput(e.target.value);
                        setPage(1);
                      }}
                      placeholder="Search merchant or order…"
                      className="h-8 pl-8 text-xs"
                    />
                  </div>

                  {!selectedFeeType && !needsAttentionOnly && (
                    <Button
                      type="button"
                      variant={includeZeroFeeOrders ? "secondary" : "outline"}
                      size="sm"
                      onClick={() => {
                        setIncludeZeroFeeOrders((prev) => !prev);
                        setPage(1);
                      }}
                      className="h-8 text-xs"
                    >
                      {includeZeroFeeOrders
                        ? "Showing ₹0-fee orders"
                        : "Include ₹0-fee orders"}
                    </Button>
                  )}

                  <div
                    className="inline-flex items-center rounded-lg border border-border bg-muted/40 p-0.5"
                    role="group"
                    aria-label="Sort orders"
                  >
                    {(
                      [
                        { id: "latest", label: "Latest" },
                        { id: "highest", label: "Highest" },
                      ] as const
                    ).map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => {
                          setSortOption(opt.id);
                          setPage(1);
                        }}
                        aria-pressed={sortOption === opt.id}
                        className={cn(
                          "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                          sortOption === opt.id
                            ? "bg-card text-foreground shadow-xs"
                            : "text-muted-foreground hover:text-foreground"
                        )}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                {hasActiveFilters && (
                  <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border/70 bg-muted/25 px-3 py-2 text-xs">
                    <Filter className="h-3.5 w-3.5 text-muted-foreground" />
                    <span className="text-muted-foreground">Active:</span>
                    {selectedFeeMeta && (
                      <Badge variant="secondary" className="gap-1">
                        <span>{selectedFeeMeta.label}</span>
                        <button
                          type="button"
                          onClick={() => handleSelectFeeType(null)}
                          aria-label={`Remove ${selectedFeeMeta.label} filter`}
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </Badge>
                    )}
                    {selectedServiceMeta && (
                      <Badge variant="secondary" className="gap-1">
                        <span>{selectedServiceMeta.label}</span>
                        <button
                          type="button"
                          onClick={() => handleSelectService(null)}
                          aria-label={`Remove ${selectedServiceMeta.label} filter`}
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </Badge>
                    )}
                    {needsAttentionOnly && (
                      <Badge variant="secondary" className="gap-1">
                        <span>Needs attention</span>
                        <button
                          type="button"
                          onClick={() => handleToggleNeedsAttention(false)}
                          aria-label="Remove needs attention filter"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </Badge>
                    )}
                    {debouncedSearch && (
                      <Badge variant="secondary" className="gap-1">
                        <span>&ldquo;{debouncedSearch}&rdquo;</span>
                        <button
                          type="button"
                          onClick={() => {
                            setSearchInput("");
                            setDebouncedSearch("");
                            setPage(1);
                          }}
                          aria-label="Clear search"
                        >
                          <X className="h-3 w-3" />
                        </button>
                      </Badge>
                    )}
                    <Button
                      type="button"
                      variant="ghost"
                      size="xs"
                      onClick={handleClearFilters}
                      className="ml-auto h-6 px-2 text-xs"
                    >
                      Clear all
                    </Button>
                  </div>
                )}

                {isBillsLoading ? (
                  <BillListSkeleton count={5} />
                ) : billsError ? (
                  <div className="rounded-lg border border-red-200 bg-red-50/70 p-4 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
                    {getApiErrorMessage(billsError, "Failed to load orders.")}
                  </div>
                ) : !billsData || billsData.items.length === 0 ? (
                  <div className="rounded-lg border border-dashed border-border bg-muted/20 px-4 py-10 text-center">
                    <p className="text-sm font-medium text-foreground">
                      No matching orders
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {selectedFeeMeta || selectedServiceMeta || debouncedSearch
                        ? "Try removing one or more filters to view orders."
                        : "All orders in this period have ₹0 in hidden platform fees."}
                    </p>
                    {hasActiveFilters && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={handleClearFilters}
                        className="mt-3"
                      >
                        Reset filters
                      </Button>
                    )}
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {billsData.items.map((bill) => (
                      <BillCard
                        key={bill.id}
                        bill={bill}
                        selected={drawerOpen && drawerBillId === bill.id}
                        onSelect={(selected) => {
                          setDrawerBillId(selected.id);
                          setDrawerOpen(true);
                        }}
                      />
                    ))}
                  </div>
                )}

                {billsData && billsData.total > 0 && (
                  <BillsPaginationBar
                    items={billsData.items}
                    page={page}
                    pageSize={pageSize}
                    total={billsData.total}
                    hasMore={billsData.has_more}
                    onPageChange={setPage}
                    onPageSizeChange={(nextSize) => {
                      setPageSize(nextSize);
                      setPage(1);
                    }}
                  />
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
        onBillUpdated={() => {
          void mutateBills();
          void mutateGlobal(isBillsCacheKey);
          void mutateGlobal(SYSTEM_STATUS_SWR_KEY);
        }}
      />
    </AppShell>
  );
}
