"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import {
  CheckCircle2,
  Filter,
  IndianRupee,
  Percent,
  Receipt,
  Search,
  ShoppingBag,
  Tag,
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
import { FeaturedFoodReceiptCard } from "@/components/food/FeaturedFoodReceiptCard";
import { FoodBreakdownCard } from "@/components/food/FoodBreakdownCard";
import { TopDishesCard } from "@/components/food/TopDishesCard";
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
import type { ServiceName } from "@/types";
import { useSearchParams } from "next/navigation";

const NOOP_SUBSCRIBE = () => () => {};
const getServerTzOffset = () => 330;

interface UrlFoodPayload {
  month: string | null;
  merchant: string | null;
  dish: string | null;
  attention: boolean;
}

function UrlFoodSync({
  onApplyUrlState,
}: {
  onApplyUrlState: (payload: UrlFoodPayload) => void;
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
    const rawDish = searchParams.get("dish");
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
    const parsedDish =
      rawDish && rawDish.trim().length > 0 ? rawDish.trim() : null;
    const parsedAttention = rawAttention === "1" || rawAttention === "true";

    if (
      previousQuery !== null ||
      parsedMonth !== null ||
      parsedMerchant !== null ||
      parsedDish !== null ||
      parsedAttention
    ) {
      onApplyUrlState({
        month: parsedMonth,
        merchant: parsedMerchant,
        dish: parsedDish,
        attention: parsedAttention,
      });
    }
  }, [queryKey, searchParams, onApplyUrlState]);

  return null;
}

interface FoodDashboardViewProps {
  activeService?: ServiceName;
}

export function FoodDashboardView({ activeService }: FoodDashboardViewProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const serviceMeta = activeService ? getServiceMeta(activeService) : undefined;
  const foodMeta = VERTICAL_META.food;
  const accentColor = serviceMeta?.color ?? foodMeta.color;
  const basePath = activeService ? `/food/${activeService}` : "/food";

  const [selectedMonth, setSelectedMonth] = useState<string>("all");
  const tzOffsetMinutes = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getLocalTimezoneOffsetMinutes,
    getServerTzOffset
  );

  const [selectedRestaurant, setSelectedRestaurant] = useState<string | null>(
    null
  );
  const [selectedDish, setSelectedDish] = useState<string | null>(null);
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
      merchant: string | null;
      dish: string | null;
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
      if (next.dish) {
        params.set("dish", next.dish);
      }
      if (next.attention) {
        params.set("attention", "1");
      }
      const qs = params.toString();
      window.history.replaceState(null, "", qs ? `${basePath}?${qs}` : basePath);
    },
    [basePath]
  );

  const handleApplyUrlState = useCallback((payload: UrlFoodPayload) => {
    if (payload.month !== null) {
      setSelectedMonth(payload.month);
    }
    setSelectedRestaurant(payload.merchant);
    setSelectedDish(payload.dish);
    if (payload.dish) {
      setSearchInput(payload.dish);
      setDebouncedSearch(payload.dish);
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
    error: healthError,
    mutate: mutateHealth,
  } = useHealth();
  const { data: authStatus } = useAuthStatus();

  const {
    data: foodStats,
    isLoading: isStatsLoading,
    error: statsError,
  } = useVerticalStats("food", {
    service: activeService,
    ...statsDateParams,
    merchants_limit: 12,
    items_limit: 12,
    tz_offset_minutes: tzOffsetMinutes,
  });

  const { data: prevFoodStats } = useVerticalStats(
    prevMonthBounds ? "food" : null,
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
      vertical: "food",
      service: activeService,
      granularity: "month",
      tz_offset_minutes: tzOffsetMinutes,
    });

  const { data: dailyTimeline, isLoading: isDailyTimelineLoading } =
    useTimelineStats(
      monthBounds
        ? {
            vertical: "food",
            service: activeService,
            granularity: "day",
            date_from: monthBounds.dateFrom,
            date_to: monthBounds.dateTo,
            tz_offset_minutes: tzOffsetMinutes,
          }
        : null
    );

  const effectiveSearch = selectedDish || debouncedSearch || undefined;

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills({
    vertical: "food",
    service: activeService,
    ...(monthBounds
      ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
      : {}),
    ...(selectedRestaurant ? { merchant: selectedRestaurant } : {}),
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
      merchant: selectedRestaurant,
      dish: selectedDish,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectRestaurant = (restaurant: string | null) => {
    setSelectedRestaurant(restaurant);
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: restaurant,
      dish: selectedDish,
      attention: needsAttentionOnly,
    });
    if (restaurant) {
      scrollToSection("food-orders");
    }
  };

  const handleSelectDish = (dishName: string | null) => {
    setSelectedDish(dishName);
    setSearchInput(dishName ?? "");
    setDebouncedSearch(dishName ?? "");
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: selectedRestaurant,
      dish: dishName,
      attention: needsAttentionOnly,
    });
    if (dishName) {
      scrollToSection("food-orders");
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
      merchant: selectedRestaurant,
      dish: selectedDish,
      attention: nextState,
    });
    if (nextState) {
      scrollToSection("food-orders");
    }
  };

  const handleClearOrderFilters = () => {
    setSelectedRestaurant(null);
    setSelectedDish(null);
    setSearchInput("");
    setDebouncedSearch("");
    setNeedsAttentionOnly(false);
    setSortBy("order_date");
    setPreviewedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      merchant: null,
      dish: null,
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
  const foodInsights = foodStats?.food_insights;
  const topRestaurants =
    foodInsights?.top_restaurants ?? foodStats?.top_merchants ?? [];
  const topDishes = foodInsights?.top_dishes ?? foodStats?.top_items ?? [];

  const spendTrend = computeMoMTrend(
    foodStats?.total_spend,
    prevFoodStats?.total_spend,
    prevMonthShort
  );
  const ordersTrend = computeMoMTrend(
    foodStats?.bill_count,
    prevFoodStats?.bill_count,
    prevMonthShort
  );
  const feesTrend = computeMoMTrend(
    foodStats?.total_hidden_fees,
    prevFoodStats?.total_hidden_fees,
    prevMonthShort
  );
  const discountsTrend = computeMoMTrend(
    foodStats?.total_discounts,
    prevFoodStats?.total_discounts,
    prevMonthShort
  );

  const hasActiveOrderFilters = Boolean(
    selectedRestaurant ||
      selectedDish ||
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

  const pageTitle = serviceMeta ? `Food · ${serviceMeta.label}` : "Food";
  const pageSubtitle = serviceMeta
    ? `${serviceMeta.label} food delivery analytics, cost split & itemized receipts`
    : "Zomato (active) · Swiggy (Soon)";
  const scopeLabel = serviceMeta ? serviceMeta.label : "All Food";

  const showEmptyFoodDashboard =
    !isStatsLoading && !statsError && foodStats?.bill_count === 0;

  return (
    <AppShell title={pageTitle} subtitle={pageSubtitle}>
      <div className="space-y-6">
        <Suspense fallback={null}>
          <UrlFoodSync onApplyUrlState={handleApplyUrlState} />
        </Suspense>

        {/* Service Subsection Bar: All Food | Zomato | Swiggy [Soon] */}
        <ServiceSubsectionBar
          vertical="food"
          activeService={activeService}
        />

        {/* Food Toolbar: Period summary, MonthPicker, Detail coverage, Upload PDF */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-foreground">
              {scopeLabel} · {periodDisplayTitle}
            </h2>
            <p className="text-xs text-muted-foreground">
              {foodStats
                ? `${foodStats.bill_count} ${
                    foodStats.bill_count === 1 ? "order" : "orders"
                  } captured${
                    topRestaurants.length > 0
                      ? ` across ${topRestaurants.length} ${
                          topRestaurants.length === 1
                            ? "restaurant"
                            : "restaurants"
                        }`
                      : ""
                  }${
                    authStatus?.last_synced
                      ? ` · Gmail synced ${formatRelativeTime(authStatus.last_synced)}`
                      : ""
                  }`
                : "Dissect food item spend vs delivery, platform, packaging, taxes, and coupons"}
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
              coverage={foodStats?.detail_coverage}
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
          fallbackMessage="Start MongoDB and FastAPI to view Food analytics."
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

        {/* Food KPI Row: Food spend, Orders, Fees as % of food, Coupons saved */}
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <KPICard
            label="Food spend"
            value={formatINR(foodStats?.total_spend ?? 0)}
            accentColor={accentColor}
            trend={spendTrend.trend}
            trendDirection={spendTrend.direction}
            subtitle={
              foodStats
                ? `Avg ${formatINR(foodStats.avg_order_value)} per order`
                : "Total food delivery spend"
            }
            icon={<IndianRupee className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("food-cost-split")}
          />

          <KPICard
            label="Orders"
            value={foodStats?.bill_count ?? 0}
            trend={ordersTrend.trend}
            trendDirection={ordersTrend.direction}
            subtitle={
              foodStats
                ? `${foodStats.detail_coverage.full_count} full · ${topRestaurants.length} restaurants`
                : "Food delivery orders"
            }
            icon={<ShoppingBag className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => {
              handleClearOrderFilters();
              scrollToSection("food-orders");
            }}
          />

          <KPICard
            label="Fees as % of food"
            value={`${(foodStats?.fees_pct_of_spend ?? 0).toFixed(1)}%`}
            valueClassName="text-amber-700 dark:text-amber-400"
            trend={feesTrend.trend}
            trendDirection={feesTrend.direction}
            subtitle={
              foodStats
                ? `${formatINR(foodStats.total_hidden_fees)} fees · ${formatINR(
                    foodInsights?.avg_fee_per_order ?? 0
                  )}/order`
                : "Delivery, platform & packaging"
            }
            icon={<Percent className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("food-cost-split")}
          />

          <KPICard
            label="Coupons saved"
            value={formatINR(foodStats?.total_discounts ?? 0)}
            valueClassName="text-emerald-600 dark:text-emerald-400"
            trend={discountsTrend.trend}
            trendDirection={discountsTrend.direction}
            subtitle={
              foodStats && foodStats.bill_count > 0
                ? `${foodInsights?.coupon_usage_count ?? 0}/${
                    foodStats.bill_count
                  } orders (${Math.round(foodInsights?.coupon_usage_pct ?? 0)}%)`
                : "Promo & coupon savings"
            }
            icon={<Tag className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => {
              setSortBy("total_paid");
              setPage(1);
              scrollToSection("food-orders");
            }}
          />
        </div>

        {showEmptyFoodDashboard ? (
          <EmptyState
            title={
              monthBounds
                ? `No ${scopeLabel} orders in ${monthBounds.label}`
                : `No ${scopeLabel} orders captured yet`
            }
            description={
              monthBounds
                ? "Switch back to All Time or pick another month with recorded food orders."
                : "Connect Gmail in Settings to sync your Zomato order receipts automatically, or upload a Zomato PDF invoice."
            }
            actionLabel={
              monthBounds
                ? "View All Time"
                : authStatus?.connected
                  ? "Upload Food PDF"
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
            secondaryActionLabel={monthBounds ? "Upload Food PDF" : "All Overview"}
            secondaryActionHref={monthBounds ? undefined : "/"}
            onSecondaryAction={
              monthBounds ? () => pdfInputRef.current?.click() : undefined
            }
          />
        ) : (
          <>
            {/* Band 2: Where your money went + Top restaurants | Selected/Latest Order Receipt */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <FoodBreakdownCard
                costSplit={foodStats?.cost_split}
                topRestaurants={topRestaurants}
                totalDiscounts={foodStats?.total_discounts ?? 0}
                totalHiddenFees={foodStats?.total_hidden_fees ?? 0}
                netFeeImpact={foodStats?.net_fee_impact ?? 0}
                selectedRestaurant={selectedRestaurant}
                onSelectRestaurant={handleSelectRestaurant}
                baseColor={accentColor}
                isLoading={isStatsLoading}
              />

              <FeaturedFoodReceiptCard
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

            {/* Band 3: Most ordered dishes | Food Spend Timeline */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <TopDishesCard
                dishes={topDishes}
                foodInsights={foodInsights}
                selectedDish={selectedDish}
                onSelectDish={handleSelectDish}
                accentColor={accentColor}
                isLoading={isStatsLoading}
              />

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
                    ? "Daily food spend vs hidden fees for the selected month"
                    : "Monthly food spend vs hidden fees — click a bar to drill into that month"
                }
                primaryColor={accentColor}
                primaryLabel="Food & taxes"
                emptyMessage="No food timeline data recorded for this timeframe yet."
              />
            </div>

            {/* Band 4: Paginated Food Orders List */}
            <Card id="food-orders">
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
                    Click any order to inspect itemized dishes, PDFs, fees, and
                    ratings
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative w-full sm:w-56">
                    <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={searchInput}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSearchInput(val);
                        if (selectedDish && val !== selectedDish) {
                          setSelectedDish(null);
                        }
                        setPage(1);
                      }}
                      placeholder="Search restaurant, dish, ID…"
                      aria-label="Search food orders"
                      className="h-8 pl-8 pr-7 text-xs"
                    />
                    {searchInput && (
                      <button
                        type="button"
                        onClick={() => {
                          setSearchInput("");
                          setDebouncedSearch("");
                          if (selectedDish) {
                            handleSelectDish(null);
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
                    {selectedRestaurant && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectRestaurant(null)}
                        className="gap-1"
                      >
                        <span>Restaurant: {selectedRestaurant}</span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {selectedDish && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectDish(null)}
                        className="gap-1"
                      >
                        <span>Dish: {selectedDish}</span>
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
                      "Unable to load food orders from backend."
                    )}
                  </p>
                ) : !billsData || billsData.items.length === 0 ? (
                  <EmptyState
                    title={
                      needsAttentionOnly
                        ? "All food orders have full breakdowns"
                        : "No food orders match this filter"
                    }
                    description={
                      needsAttentionOnly
                        ? "There are no totals-only or flagged food orders in this timeframe."
                        : "Try clearing the restaurant, dish, search, or month filter."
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
