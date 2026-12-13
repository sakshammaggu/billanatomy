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
  CalendarClock,
  CheckCircle2,
  Filter,
  IndianRupee,
  Receipt,
  Search,
  ShoppingBasket,
  ShoppingCart,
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
import { BasketHistogramCard } from "@/components/quick-commerce/BasketHistogramCard";
import { FeaturedQuickCommerceCard } from "@/components/quick-commerce/FeaturedQuickCommerceCard";
import { MostBoughtItemsCard } from "@/components/quick-commerce/MostBoughtItemsCard";
import { QuickCommerceBreakdownCard } from "@/components/quick-commerce/QuickCommerceBreakdownCard";
import { SmallCartInsightStrip } from "@/components/quick-commerce/SmallCartInsightStrip";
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
  formatINR,
  formatMonthLabel,
  formatRelativeTime,
  getLocalTimezoneOffsetMinutes,
  getMonthDateBounds,
  isValidMonthKey,
  scrollToSection,
  shiftMonthKey,
} from "@/lib/utils";
import type { BasketHistogramBucket, ServiceName } from "@/types";

const NOOP_SUBSCRIBE = () => () => {};
const getServerTzOffset = () => 330;

type DetailFilterMode = "all" | "full" | "totals_only";

const BASKET_BUCKET_BOUNDS: Record<
  string,
  { minAmount: number; maxAmount?: number }
> = {
  "₹0–₹199": { minAmount: 0, maxAmount: 199.99 },
  "₹200–₹499": { minAmount: 200, maxAmount: 499.99 },
  "₹500–₹999": { minAmount: 500, maxAmount: 999.99 },
  "₹1,000–₹1,999": { minAmount: 1000, maxAmount: 1999.99 },
  "₹2,000+": { minAmount: 2000 },
};

interface UrlQuickCommercePayload {
  month: string | null;
  merchant: string | null;
  item: string | null;
  bucket: string | null;
  smallCartOnly: boolean;
  detail: DetailFilterMode;
  attention: boolean;
}

function UrlQuickCommerceSync({
  onApplyUrlState,
}: {
  onApplyUrlState: (payload: UrlQuickCommercePayload) => void;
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
    const rawMerchant = searchParams.get("merchant");
    const rawItem = searchParams.get("item");
    const rawBucket = searchParams.get("bucket");
    const rawSmallCart = searchParams.get("small_cart");
    const rawDetail = searchParams.get("detail");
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
    const parsedMerchant =
      rawMerchant && rawMerchant.trim().length > 0 ? rawMerchant.trim() : null;
    const parsedItem =
      rawItem && rawItem.trim().length > 0 ? rawItem.trim() : null;
    const parsedBucket =
      rawBucket && rawBucket in BASKET_BUCKET_BOUNDS ? rawBucket : null;
    const parsedSmallCart =
      rawSmallCart === "1" || rawSmallCart === "true";
    const parsedAttention = rawAttention === "1" || rawAttention === "true";
    const parsedDetail: DetailFilterMode =
      !parsedAttention &&
      (rawDetail === "full" || rawDetail === "totals_only")
        ? rawDetail
        : "all";

    if (
      previousQuery !== null ||
      parsedMonth !== null ||
      parsedMerchant !== null ||
      parsedItem !== null ||
      parsedBucket !== null ||
      parsedSmallCart ||
      parsedDetail !== "all" ||
      parsedAttention
    ) {
      onApplyUrlState({
        month: parsedMonth,
        merchant: parsedMerchant,
        item: parsedItem,
        bucket: parsedBucket,
        smallCartOnly: parsedSmallCart,
        detail: parsedDetail,
        attention: parsedAttention,
      });
    }
  }, [queryKey, searchParams, onApplyUrlState]);

  return null;
}

interface QuickCommerceDashboardViewProps {
  activeService?: ServiceName;
}

export function QuickCommerceDashboardView({
  activeService,
}: QuickCommerceDashboardViewProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const serviceMeta = activeService ? getServiceMeta(activeService) : undefined;
  const qcMeta = VERTICAL_META.quick_commerce;
  const accentColor = serviceMeta?.color ?? qcMeta.color;
  const chartBaseColor = qcMeta.color;
  const timelineFeesColor = "#D97706";
  const basePath = activeService
    ? `/quick-commerce/${activeService}`
    : "/quick-commerce";

  const [selectedMonth, setSelectedMonth] = useState<string>("all");
  const tzOffsetMinutes = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getLocalTimezoneOffsetMinutes,
    getServerTzOffset
  );

  const [selectedStore, setSelectedStore] = useState<string | null>(null);
  const [selectedItem, setSelectedItem] = useState<string | null>(null);
  const [selectedBucketLabel, setSelectedBucketLabel] = useState<string | null>(
    null
  );
  const [smallCartOnly, setSmallCartOnly] = useState(false);
  const [detailFilter, setDetailFilter] = useState<DetailFilterMode>("all");
  const [needsAttentionOnly, setNeedsAttentionOnly] = useState(false);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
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
      merchant: string | null;
      item: string | null;
      bucket: string | null;
      smallCartOnly: boolean;
      detail: DetailFilterMode;
      attention: boolean;
    }) => {
      if (typeof window === "undefined") {
        return;
      }
      const params = new URLSearchParams();
      if (next.month !== "all") {
        params.set("month", next.month);
      }
      if (next.merchant) {
        params.set("merchant", next.merchant);
      }
      if (next.item) {
        params.set("item", next.item);
      }
      if (next.bucket) {
        params.set("bucket", next.bucket);
      }
      if (next.smallCartOnly) {
        params.set("small_cart", "1");
      }
      if (next.attention) {
        params.set("attention", "1");
      } else if (next.detail !== "all") {
        params.set("detail", next.detail);
      }
      const qs = params.toString();
      window.history.replaceState(null, "", qs ? `${basePath}?${qs}` : basePath);
    },
    [basePath]
  );

  const handleApplyUrlState = useCallback((payload: UrlQuickCommercePayload) => {
    if (payload.month !== null) {
      setSelectedMonth(payload.month);
    }
    setSelectedStore(payload.merchant);
    setSelectedItem(payload.item);
    if (payload.item) {
      setSearchInput(payload.item);
      setDebouncedSearch(payload.item);
    }
    setSelectedBucketLabel(payload.bucket);
    setSmallCartOnly(payload.smallCartOnly);
    setDetailFilter(payload.detail);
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
    data: qcStats,
    isLoading: isStatsLoading,
    error: statsError,
  } = useVerticalStats("quick-commerce", {
    service: activeService,
    ...statsDateParams,
    merchants_limit: 12,
    items_limit: 15,
    tz_offset_minutes: tzOffsetMinutes,
  });

  const { data: prevQcStats } = useVerticalStats(
    prevMonthBounds ? "quick-commerce" : null,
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
      vertical: "quick_commerce",
      service: activeService,
      granularity: "month",
      tz_offset_minutes: tzOffsetMinutes,
    });

  const { data: dailyTimeline, isLoading: isDailyTimelineLoading } =
    useTimelineStats(
      monthBounds
        ? {
            vertical: "quick_commerce",
            service: activeService,
            granularity: "day",
            date_from: monthBounds.dateFrom,
            date_to: monthBounds.dateTo,
            tz_offset_minutes: tzOffsetMinutes,
          }
        : null
    );

  const effectiveSearch = selectedItem || debouncedSearch || undefined;
  const bucketBounds = selectedBucketLabel
    ? BASKET_BUCKET_BOUNDS[selectedBucketLabel]
    : undefined;
  const effectiveDetailParam = needsAttentionOnly
    ? "totals_only,parsed_needs_check"
    : detailFilter !== "all"
      ? detailFilter
      : undefined;

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills({
    vertical: "quick_commerce",
    service: activeService,
    ...(monthBounds
      ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
      : {}),
    ...(selectedStore ? { merchant: selectedStore } : {}),
    ...(bucketBounds
      ? {
          min_amount: bucketBounds.minAmount,
          ...(bucketBounds.maxAmount !== undefined
            ? { max_amount: bucketBounds.maxAmount }
            : {}),
        }
      : {}),
    ...(smallCartOnly ? { has_small_cart: true } : {}),
    ...(effectiveDetailParam ? { detail_level: effectiveDetailParam } : {}),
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
      merchant: selectedStore,
      item: selectedItem,
      bucket: selectedBucketLabel,
      smallCartOnly,
      detail: detailFilter,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectStore = (store: string | null) => {
    setSelectedStore(store);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: store,
      item: selectedItem,
      bucket: selectedBucketLabel,
      smallCartOnly,
      detail: detailFilter,
      attention: needsAttentionOnly,
    });
    if (store) {
      scrollToSection("qc-orders");
    }
  };

  const handleSelectItem = (itemName: string | null) => {
    setSelectedItem(itemName);
    setSearchInput(itemName ?? "");
    setDebouncedSearch(itemName ?? "");
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: selectedStore,
      item: itemName,
      bucket: selectedBucketLabel,
      smallCartOnly,
      detail: detailFilter,
      attention: needsAttentionOnly,
    });
    if (itemName) {
      scrollToSection("qc-orders");
    }
  };

  const handleSelectBucket = (bucket: BasketHistogramBucket | null) => {
    const nextLabel = bucket ? bucket.label : null;
    setSelectedBucketLabel(nextLabel);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: selectedStore,
      item: selectedItem,
      bucket: nextLabel,
      smallCartOnly,
      detail: detailFilter,
      attention: needsAttentionOnly,
    });
    if (nextLabel) {
      scrollToSection("qc-orders");
    }
  };

  const handleToggleSmallCart = (forceState?: boolean) => {
    const nextState =
      typeof forceState === "boolean" ? forceState : !smallCartOnly;
    setSmallCartOnly(nextState);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: selectedStore,
      item: selectedItem,
      bucket: selectedBucketLabel,
      smallCartOnly: nextState,
      detail: detailFilter,
      attention: needsAttentionOnly,
    });
    if (nextState) {
      scrollToSection("qc-orders");
    }
  };

  const handleSelectDetailFilter = (nextDetail: DetailFilterMode) => {
    setDetailFilter(nextDetail);
    setNeedsAttentionOnly(false);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: selectedStore,
      item: selectedItem,
      bucket: selectedBucketLabel,
      smallCartOnly,
      detail: nextDetail,
      attention: false,
    });
  };

  const handleToggleNeedsAttention = (forceState?: boolean) => {
    const nextState =
      typeof forceState === "boolean" ? forceState : !needsAttentionOnly;
    setNeedsAttentionOnly(nextState);
    if (nextState) {
      setDetailFilter("all");
    }
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: selectedStore,
      item: selectedItem,
      bucket: selectedBucketLabel,
      smallCartOnly,
      detail: nextState ? "all" : detailFilter,
      attention: nextState,
    });
    if (nextState) {
      scrollToSection("qc-orders");
    }
  };

  const handleClearOrderFilters = () => {
    setSelectedStore(null);
    setSelectedItem(null);
    setSelectedBucketLabel(null);
    setSmallCartOnly(false);
    setDetailFilter("all");
    setNeedsAttentionOnly(false);
    setSearchInput("");
    setDebouncedSearch("");
    setSortBy("order_date");
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: null,
      item: null,
      bucket: null,
      smallCartOnly: false,
      detail: "all",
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
  const qcInsights = qcStats?.quick_commerce_insights;
  const topStores = qcStats?.top_merchants ?? [];
  const mostBoughtItems =
    qcInsights?.most_bought_items ?? qcStats?.top_items ?? [];
  const basketHistogram = qcInsights?.basket_histogram ?? [];

  const spendTrend = computeMoMTrend(
    qcStats?.total_spend,
    prevQcStats?.total_spend,
    prevMonthShort
  );
  const ordersPerWeekTrend = computeMoMTrend(
    qcInsights?.orders_per_week,
    prevQcStats?.quick_commerce_insights?.orders_per_week,
    prevMonthShort
  );
  const avgBasketTrend = computeMoMTrend(
    qcInsights?.avg_basket_size ?? qcStats?.avg_order_value,
    prevQcStats?.quick_commerce_insights?.avg_basket_size ??
      prevQcStats?.avg_order_value,
    prevMonthShort
  );
  const smallCartTrend = computeMoMTrend(
    qcInsights?.small_cart_orders_count,
    prevQcStats?.quick_commerce_insights?.small_cart_orders_count,
    prevMonthShort
  );

  const hasActiveOrderFilters = Boolean(
    selectedStore ||
      selectedItem ||
      selectedBucketLabel ||
      smallCartOnly ||
      detailFilter !== "all" ||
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

  const pageTitle = serviceMeta
    ? `Quick Commerce · ${serviceMeta.label}`
    : "Quick Commerce";
  const pageSubtitle = serviceMeta
    ? `${serviceMeta.label} basket analysis, small-cart fees & grocery item tracking`
    : "Blinkit (active) · Instant grocery basket, small-cart & item analytics";
  const scopeLabel = serviceMeta ? serviceMeta.label : "All Quick Commerce";

  const showEmptyDashboard =
    !isStatsLoading && !statsError && qcStats?.bill_count === 0;

  const ordersPerWeekValue = qcInsights
    ? qcInsights.orders_per_week >= 10
      ? `${Math.round(qcInsights.orders_per_week)}/wk`
      : `${qcInsights.orders_per_week.toFixed(1)}/wk`
    : "0.0/wk";

  return (
    <AppShell title={pageTitle} subtitle={pageSubtitle}>
      <div className="space-y-6">
        <Suspense fallback={null}>
          <UrlQuickCommerceSync onApplyUrlState={handleApplyUrlState} />
        </Suspense>

        {/* Service Subsection Bar: All Quick Commerce | Blinkit */}
        <ServiceSubsectionBar
          vertical="quick_commerce"
          activeService={activeService}
        />

        {/* Toolbar */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-foreground">
              {scopeLabel} · {periodDisplayTitle}
            </h2>
            <p className="text-xs text-muted-foreground">
              {qcStats
                ? `${qcStats.bill_count} ${
                    qcStats.bill_count === 1 ? "order" : "orders"
                  } captured · ${qcStats.detail_coverage.full_count} full · ${
                    qcStats.detail_coverage.totals_only_count
                  } totals only${
                    authStatus?.last_synced
                      ? ` · Gmail synced ${formatRelativeTime(authStatus.last_synced)}`
                      : ""
                  }`
                : "Dissect grocery baskets, small-cart surcharges, handling fees, and repeat items"}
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
              coverage={qcStats?.detail_coverage}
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
          fallbackMessage="Start MongoDB and FastAPI to view Quick Commerce analytics."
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

        {/* KPI Row: Spend, Orders/week, Avg basket, Small-cart orders */}
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <KPICard
            label="Spend"
            value={formatINR(qcStats?.total_spend ?? 0)}
            accentColor={accentColor}
            trend={spendTrend.trend}
            trendDirection={spendTrend.direction}
            subtitle={
              qcStats
                ? `${qcStats.bill_count} orders · ${formatINR(
                    qcStats.total_hidden_fees
                  )} fees`
                : "Total quick commerce spend"
            }
            icon={<IndianRupee className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("qc-cost-split")}
          />

          <KPICard
            label="Orders / week"
            value={ordersPerWeekValue}
            trend={ordersPerWeekTrend.trend}
            trendDirection={ordersPerWeekTrend.direction}
            subtitle={
              qcStats && qcInsights
                ? `${qcStats.bill_count} total · ${qcInsights.avg_items_per_order.toFixed(
                    1
                  )} items/order`
                : "Weekly ordering cadence"
            }
            icon={<CalendarClock className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => {
              handleClearOrderFilters();
              scrollToSection("qc-orders");
            }}
          />

          <KPICard
            label="Avg basket"
            value={formatINR(
              qcInsights?.avg_basket_size ?? qcStats?.avg_order_value ?? 0
            )}
            trend={avgBasketTrend.trend}
            trendDirection={avgBasketTrend.direction}
            subtitle={
              qcStats
                ? `${qcStats.detail_coverage.full_count} full · ${qcStats.detail_coverage.totals_only_count} totals only`
                : "Average order value"
            }
            icon={<ShoppingBasket className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("qc-histogram")}
          />

          <KPICard
            label="Small-cart orders"
            value={qcInsights?.small_cart_orders_count ?? 0}
            valueClassName={
              (qcInsights?.small_cart_orders_count ?? 0) > 0
                ? "text-amber-700 dark:text-amber-400"
                : undefined
            }
            trend={smallCartTrend.trend}
            trendDirection={smallCartTrend.direction}
            subtitle={
              qcStats && qcStats.bill_count > 0
                ? `${Math.round(qcInsights?.small_cart_orders_pct ?? 0)}% of orders · ${formatINR(
                    qcInsights?.total_small_cart_fees ?? 0
                  )} fees`
                : "Orders charged small-cart fee"
            }
            icon={<ShoppingCart className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => {
              if ((qcInsights?.small_cart_orders_count ?? 0) > 0) {
                handleToggleSmallCart();
              } else {
                scrollToSection("qc-small-cart-insight");
              }
            }}
          />
        </div>

        {showEmptyDashboard ? (
          <EmptyState
            title={
              monthBounds
                ? `No ${scopeLabel} orders in ${monthBounds.label}`
                : `No ${scopeLabel} orders captured yet`
            }
            description={
              monthBounds
                ? "Switch back to All Time or pick another month with recorded Blinkit orders."
                : "Connect Gmail in Settings to sync Blinkit invoice links & PDFs automatically, or upload a Blinkit PDF invoice."
            }
            actionLabel={
              monthBounds
                ? "View All Time"
                : authStatus?.connected
                  ? "Upload Blinkit PDF"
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
              monthBounds ? "Upload Blinkit PDF" : "All Overview"
            }
            secondaryActionHref={monthBounds ? undefined : "/"}
            onSecondaryAction={
              monthBounds ? () => pdfInputRef.current?.click() : undefined
            }
          />
        ) : (
          <>
            {/* Insight Strip: Small-cart fee analysis */}
            <SmallCartInsightStrip
              qcInsights={qcInsights}
              detailCoverage={qcStats?.detail_coverage}
              billCount={qcStats?.bill_count ?? 0}
              smallCartOnly={smallCartOnly}
              onToggleSmallCart={handleToggleSmallCart}
              onFilterTotalsOnly={() => {
                handleSelectDetailFilter("totals_only");
                scrollToSection("qc-orders");
              }}
              isLoading={isStatsLoading}
            />

            {/* Band 2: Basket Size Histogram | Basket Receipt Spotlight */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <BasketHistogramCard
                buckets={basketHistogram}
                avgBasketSize={
                  qcInsights?.avg_basket_size ?? qcStats?.avg_order_value ?? 0
                }
                smallCartCount={qcInsights?.small_cart_orders_count ?? 0}
                selectedBucketLabel={selectedBucketLabel}
                onSelectBucket={handleSelectBucket}
                barColor={chartBaseColor}
                isLoading={isStatsLoading}
              />

              <FeaturedQuickCommerceCard
                bills={billsData?.items}
                selectedBillId={previewedBillId}
                onSelectBillId={setPreviewedBillId}
                onOpenDrawer={(id) => {
                  setDrawerBillId(id);
                  setDrawerOpen(true);
                }}
                onUploadPdf={() => pdfInputRef.current?.click()}
                isLoadingList={isBillsLoading}
              />
            </div>

            {/* Band 3: Cost Split & Dark Stores | Most Bought Items */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <QuickCommerceBreakdownCard
                costSplit={qcStats?.cost_split}
                topStores={topStores}
                qcInsights={qcInsights}
                totalDiscounts={qcStats?.total_discounts ?? 0}
                totalHiddenFees={qcStats?.total_hidden_fees ?? 0}
                netFeeImpact={qcStats?.net_fee_impact ?? 0}
                selectedStore={selectedStore}
                onSelectStore={handleSelectStore}
                baseColor={chartBaseColor}
                isLoading={isStatsLoading}
              />

              <MostBoughtItemsCard
                items={mostBoughtItems}
                qcInsights={qcInsights}
                selectedItem={selectedItem}
                onSelectItem={handleSelectItem}
                accentColor={chartBaseColor}
                isLoading={isStatsLoading}
              />
            </div>

            {/* Band 4: Spend Trend */}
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
                  ? "Daily quick commerce spend vs handling, delivery & small-cart fees"
                  : "Monthly quick commerce spend vs fees — click a bar to drill into that month"
              }
              primaryColor={chartBaseColor}
              feesColor={timelineFeesColor}
              primaryLabel="Groceries & taxes"
              emptyMessage="No quick commerce timeline data recorded for this timeframe yet."
            />

            {/* Band 5: Paginated Orders List (Totals-only vs Full visually distinct) */}
            <Card id="qc-orders">
              <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base font-semibold">
                    <Receipt className="h-4 w-4 text-muted-foreground" />
                    <span>{scopeLabel} orders</span>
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
                    Full itemized invoices appear solid; totals-only email stubs
                    appear dashed amber for PDF enrichment
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative w-full sm:w-52">
                    <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={searchInput}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSearchInput(val);
                        if (selectedItem && val !== selectedItem) {
                          setSelectedItem(null);
                        }
                        setPage(1);
                      }}
                      placeholder="Search item, store, ID…"
                      aria-label="Search quick commerce orders"
                      className="h-8 pl-8 pr-7 text-xs"
                    />
                    {searchInput && (
                      <button
                        type="button"
                        onClick={() => {
                          setSearchInput("");
                          setDebouncedSearch("");
                          if (selectedItem) {
                            handleSelectItem(null);
                          }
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
                      variant={
                        !needsAttentionOnly && detailFilter === "all"
                          ? "secondary"
                          : "ghost"
                      }
                      onClick={() => handleSelectDetailFilter("all")}
                    >
                      All
                    </Button>
                    <Button
                      type="button"
                      size="xs"
                      variant={
                        !needsAttentionOnly && detailFilter === "full"
                          ? "secondary"
                          : "ghost"
                      }
                      onClick={() => handleSelectDetailFilter("full")}
                    >
                      Full
                    </Button>
                    <Button
                      type="button"
                      size="xs"
                      variant={
                        !needsAttentionOnly && detailFilter === "totals_only"
                          ? "secondary"
                          : "ghost"
                      }
                      onClick={() => handleSelectDetailFilter("totals_only")}
                    >
                      Totals only
                    </Button>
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
                    variant={smallCartOnly ? "default" : "outline"}
                    onClick={() => handleToggleSmallCart()}
                    className="h-8 gap-1"
                  >
                    <ShoppingCart className="h-3 w-3" />
                    <span>Small-cart</span>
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
                {hasActiveOrderFilters && (
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedStore && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectStore(null)}
                        className="gap-1"
                      >
                        <span>Store: {selectedStore}</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {selectedItem && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectItem(null)}
                        className="gap-1"
                      >
                        <span>Item: {selectedItem}</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {selectedBucketLabel && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectBucket(null)}
                        className="gap-1"
                      >
                        <span>Basket: {selectedBucketLabel}</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {smallCartOnly && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleToggleSmallCart(false)}
                        className="gap-1"
                      >
                        <span>Small-cart fee only</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {!needsAttentionOnly && detailFilter !== "all" && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectDetailFilter("all")}
                        className="gap-1"
                      >
                        <span>
                          Breakdown:{" "}
                          {detailFilter === "full" ? "Full" : "Totals only"}
                        </span>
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
                      onClick={handleClearOrderFilters}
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
                      "Unable to load quick commerce orders from backend."
                    )}
                  </p>
                ) : !billsData || billsData.items.length === 0 ? (
                  <EmptyState
                    title={
                      needsAttentionOnly
                        ? "All quick commerce orders have full breakdowns"
                        : "No quick commerce orders match this filter"
                    }
                    description={
                      needsAttentionOnly
                        ? "There are no totals-only or flagged orders in this timeframe."
                        : "Try clearing the store, item, basket bracket, or breakdown filter."
                    }
                    actionLabel={
                      hasActiveOrderFilters ? "Clear Filters" : "View All Time"
                    }
                    onAction={
                      hasActiveOrderFilters
                        ? handleClearOrderFilters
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
