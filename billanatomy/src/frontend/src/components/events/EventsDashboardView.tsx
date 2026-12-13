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
  CalendarDays,
  CheckCircle2,
  Filter,
  IndianRupee,
  Percent,
  Search,
  Ticket,
  Upload,
  X,
  XCircle,
} from "lucide-react";
import { useSWRConfig } from "swr";

import { BillsPaginationBar, OrderDetailDrawer } from "@/components/bills";
import {
  BackendStatusBanner,
  BillListSkeleton,
  DetailCoverageBadge,
  EmptyState,
  KPICard,
  MonthPicker,
  SpendTimelineCard,
} from "@/components/dashboard";
import { ConvenienceFeeCard } from "@/components/events/ConvenienceFeeCard";
import { EventBookingCard } from "@/components/events/EventBookingCard";
import { EventsBreakdownCard } from "@/components/events/EventsBreakdownCard";
import { TopVenuesCard } from "@/components/events/TopVenuesCard";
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
  formatEventTypeLabel,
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

type EventSortOption = "latest" | "earliest" | "highest";

interface UrlEventsPayload {
  month: string | null;
  eventType: string | null;
  venue: string | null;
  attention: boolean;
}

function UrlEventsSync({
  onApplyUrlState,
}: {
  onApplyUrlState: (payload: UrlEventsPayload) => void;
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
    const rawType = searchParams.get("event_type");
    const rawVenue = searchParams.get("venue");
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
    const parsedType =
      rawType && rawType.trim().length > 0 ? rawType.trim().toLowerCase() : null;
    const parsedVenue =
      rawVenue && rawVenue.trim().length > 0 ? rawVenue.trim() : null;
    const parsedAttention = rawAttention === "1" || rawAttention === "true";

    if (
      previousQuery !== null ||
      parsedMonth !== null ||
      parsedType !== null ||
      parsedVenue !== null ||
      parsedAttention
    ) {
      onApplyUrlState({
        month: parsedMonth,
        eventType: parsedType,
        venue: parsedVenue,
        attention: parsedAttention,
      });
    }
  }, [queryKey, searchParams, onApplyUrlState]);

  return null;
}

interface EventsDashboardViewProps {
  activeService?: ServiceName;
}

export function EventsDashboardView({ activeService }: EventsDashboardViewProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const pdfInputRef = useRef<HTMLInputElement | null>(null);

  const serviceMeta = activeService ? getServiceMeta(activeService) : undefined;
  const eventsMeta = VERTICAL_META.events;
  const accentColor = serviceMeta?.color ?? eventsMeta.color;
  const timelineFeesColor = "#9A3412";
  const basePath = activeService ? `/events/${activeService}` : "/events";

  const [selectedMonth, setSelectedMonth] = useState<string>("all");
  const tzOffsetMinutes = useSyncExternalStore(
    NOOP_SUBSCRIBE,
    getLocalTimezoneOffsetMinutes,
    getServerTzOffset
  );

  const [selectedEventType, setSelectedEventType] = useState<string | null>(
    null
  );
  const [selectedVenue, setSelectedVenue] = useState<string | null>(null);
  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [needsAttentionOnly, setNeedsAttentionOnly] = useState(false);
  const [sortOption, setSortOption] = useState<EventSortOption>("latest");

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<number>(10);

  const [expandedBillId, setExpandedBillId] = useState<string | null>(null);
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
      eventType: string | null;
      venue: string | null;
      attention: boolean;
    }) => {
      if (typeof window === "undefined") {
        return;
      }
      const params = new URLSearchParams();
      if (next.month !== "all") {
        params.set("month", next.month);
      }
      if (next.eventType) {
        params.set("event_type", next.eventType);
      }
      if (next.venue) {
        params.set("venue", next.venue);
      }
      if (next.attention) {
        params.set("attention", "1");
      }
      const qs = params.toString();
      window.history.replaceState(null, "", qs ? `${basePath}?${qs}` : basePath);
    },
    [basePath]
  );

  const handleApplyUrlState = useCallback((payload: UrlEventsPayload) => {
    if (payload.month !== null) {
      setSelectedMonth(payload.month);
    }
    setSelectedEventType(payload.eventType);
    setSelectedVenue(payload.venue);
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
    data: eventsStats,
    isLoading: isStatsLoading,
    error: statsError,
  } = useVerticalStats("events", {
    service: activeService,
    ...statsDateParams,
    merchants_limit: 12,
    items_limit: 12,
    tz_offset_minutes: tzOffsetMinutes,
  });

  const { data: prevEventsStats } = useVerticalStats(
    prevMonthBounds ? "events" : null,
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
      vertical: "events",
      service: activeService,
      granularity: "month",
      tz_offset_minutes: tzOffsetMinutes,
    });

  const { data: dailyTimeline, isLoading: isDailyTimelineLoading } =
    useTimelineStats(
      monthBounds
        ? {
            vertical: "events",
            service: activeService,
            granularity: "day",
            date_from: monthBounds.dateFrom,
            date_to: monthBounds.dateTo,
            tz_offset_minutes: tzOffsetMinutes,
          }
        : null
    );

  const effectiveSearch = debouncedSearch || undefined;
  const sortBy = sortOption === "highest" ? "total_paid" : "order_date";
  const sortDesc = sortOption !== "earliest";

  const {
    data: billsData,
    isLoading: isBillsLoading,
    error: billsError,
    mutate: mutateBills,
  } = useBills({
    vertical: "events",
    service: activeService,
    ...(monthBounds
      ? { date_from: monthBounds.dateFrom, date_to: monthBounds.dateTo }
      : {}),
    ...(selectedEventType ? { event_type: selectedEventType } : {}),
    ...(selectedVenue ? { venue: selectedVenue } : {}),
    ...(needsAttentionOnly
      ? { detail_level: "totals_only,parsed_needs_check" }
      : {}),
    ...(effectiveSearch ? { search: effectiveSearch } : {}),
    page,
    limit: pageSize,
    sort_by: sortBy,
    sort_desc: sortDesc,
  });

  const handleSelectMonth = (nextMonth: string) => {
    setSelectedMonth(nextMonth);
    setExpandedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: nextMonth,
      eventType: selectedEventType,
      venue: selectedVenue,
      attention: needsAttentionOnly,
    });
  };

  const handleSelectEventType = (eventType: string | null) => {
    setSelectedEventType(eventType);
    setExpandedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      eventType,
      venue: selectedVenue,
      attention: needsAttentionOnly,
    });
    if (eventType) {
      scrollToSection("events-timeline");
    }
  };

  const handleSelectVenue = (venue: string | null) => {
    setSelectedVenue(venue);
    setExpandedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      eventType: selectedEventType,
      venue,
      attention: needsAttentionOnly,
    });
    if (venue) {
      scrollToSection("events-timeline");
    }
  };

  const handleToggleNeedsAttention = (forceState?: boolean) => {
    const nextState =
      typeof forceState === "boolean" ? forceState : !needsAttentionOnly;
    setNeedsAttentionOnly(nextState);
    setExpandedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      eventType: selectedEventType,
      venue: selectedVenue,
      attention: nextState,
    });
    if (nextState) {
      scrollToSection("events-timeline");
    }
  };

  const handleClearFilters = () => {
    setSelectedEventType(null);
    setSelectedVenue(null);
    setSearchInput("");
    setDebouncedSearch("");
    setNeedsAttentionOnly(false);
    setSortOption("latest");
    setExpandedBillId(null);
    setPage(1);
    syncBrowserUrl({
      month: selectedMonth,
      eventType: null,
      venue: null,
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
        setExpandedBillId(result.bill.id);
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
  const eventsInsights = eventsStats?.events_insights;
  const spendByType = eventsInsights?.spend_by_type ?? [];
  const topVenues = eventsInsights?.top_venues ?? [];

  const spendTrend = computeMoMTrend(
    eventsStats?.total_spend,
    prevEventsStats?.total_spend,
    prevMonthShort
  );
  const bookingsTrend = computeMoMTrend(
    eventsStats?.bill_count,
    prevEventsStats?.bill_count,
    prevMonthShort
  );
  const convFeesTrend = computeMoMTrend(
    eventsInsights?.total_convenience_fees,
    prevEventsStats?.events_insights?.total_convenience_fees,
    prevMonthShort
  );
  const ticketsTrend = computeMoMTrend(
    eventsInsights?.total_tickets,
    prevEventsStats?.events_insights?.total_tickets,
    prevMonthShort
  );

  const hasActiveFilters = Boolean(
    selectedEventType ||
      selectedVenue ||
      debouncedSearch ||
      needsAttentionOnly ||
      sortOption !== "latest"
  );

  const timelinePoints = monthBounds
    ? (dailyTimeline?.points ?? [])
    : (monthlyTimeline?.points ?? []);
  const isTimelineLoading = monthBounds
    ? isDailyTimelineLoading
    : isMonthlyTimelineLoading;

  const pageTitle = serviceMeta ? `Events · ${serviceMeta.label}` : "Events";
  const pageSubtitle = serviceMeta
    ? `${serviceMeta.label} event timeline, ticket breakdowns & convenience fees`
    : "District (active) · BookMyShow (Soon)";
  const scopeLabel = serviceMeta ? serviceMeta.label : "All Events";

  const showEmptyDashboard =
    !isStatsLoading && !statsError && eventsStats?.bill_count === 0;

  return (
    <AppShell title={pageTitle} subtitle={pageSubtitle}>
      <div className="space-y-6">
        <Suspense fallback={null}>
          <UrlEventsSync onApplyUrlState={handleApplyUrlState} />
        </Suspense>

        {/* Service Subsection Bar: All Events | District | BookMyShow [Soon] */}
        <ServiceSubsectionBar
          vertical="events"
          activeService={activeService}
        />

        {/* Toolbar */}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-foreground">
              {scopeLabel} · {periodDisplayTitle}
            </h2>
            <p className="text-xs text-muted-foreground">
              {eventsStats
                ? `${eventsStats.bill_count} ${
                    eventsStats.bill_count === 1 ? "booking" : "bookings"
                  } captured${
                    eventsInsights && eventsInsights.total_tickets > 0
                      ? ` · ${eventsInsights.total_tickets} ${
                          eventsInsights.total_tickets === 1
                            ? "ticket"
                            : "tickets"
                        }`
                      : ""
                  }${
                    topVenues.length > 0
                      ? ` across ${topVenues.length} ${
                          topVenues.length === 1 ? "venue" : "venues"
                        }`
                      : ""
                  }${
                    authStatus?.last_synced
                      ? ` · Gmail synced ${formatRelativeTime(authStatus.last_synced)}`
                      : ""
                  }`
                : "Dissect movies, concerts, and dining spend vs convenience fees"}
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
              coverage={eventsStats?.detail_coverage}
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
          fallbackMessage="Start MongoDB and FastAPI to view Events analytics."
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

        {/* KPI Row: Total spend, Bookings, Convenience fees, Tickets & passes */}
        <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
          <KPICard
            label="Total spend"
            value={formatINR(eventsStats?.total_spend ?? 0)}
            accentColor={accentColor}
            trend={spendTrend.trend}
            trendDirection={spendTrend.direction}
            subtitle={
              eventsStats
                ? `Avg ${formatINR(eventsStats.avg_order_value)} per booking`
                : "Total events & entertainment spend"
            }
            icon={<IndianRupee className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("events-spend-by-type")}
          />

          <KPICard
            label="Bookings"
            value={eventsStats?.bill_count ?? 0}
            trend={bookingsTrend.trend}
            trendDirection={bookingsTrend.direction}
            subtitle={
              eventsStats
                ? `${eventsStats.detail_coverage.full_count} full · ${topVenues.length} ${
                    topVenues.length === 1 ? "venue" : "venues"
                  }`
                : "Captured confirmations"
            }
            icon={<CalendarDays className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => {
              handleClearFilters();
              scrollToSection("events-timeline");
            }}
          />

          <KPICard
            label="Convenience fees"
            value={formatINR(eventsInsights?.total_convenience_fees ?? 0)}
            valueClassName="text-amber-700 dark:text-amber-400"
            trend={convFeesTrend.trend}
            trendDirection={convFeesTrend.direction}
            subtitle={
              eventsInsights && eventsStats && eventsStats.bill_count > 0
                ? `${eventsInsights.convenience_fee_pct_of_spend.toFixed(1)}% of spend · ${formatINR(
                    eventsInsights.avg_convenience_fee
                  )}/booking`
                : "Booking & platform convenience fees"
            }
            icon={<Percent className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("events-convenience-fees")}
          />

          <KPICard
            label="Tickets & passes"
            value={eventsInsights?.total_tickets ?? 0}
            trend={ticketsTrend.trend}
            trendDirection={ticketsTrend.direction}
            subtitle={
              eventsInsights
                ? eventsInsights.total_fnb_spend > 0
                  ? `Incl. ${formatINR(eventsInsights.total_fnb_spend)} F&B`
                  : `${eventsInsights.bookings_with_conv_fee_count}/${
                      eventsInsights.total_bookings
                    } fee-bearing`
                : "Tickets across bookings"
            }
            icon={<Ticket className="h-4 w-4" />}
            isLoading={isStatsLoading}
            onClick={() => scrollToSection("events-timeline")}
          />
        </div>

        {showEmptyDashboard ? (
          <EmptyState
            title={
              monthBounds
                ? `No ${scopeLabel} bookings in ${monthBounds.label}`
                : `No ${scopeLabel} bookings captured yet`
            }
            description={
              monthBounds
                ? "Switch back to All Time or pick another month with recorded events."
                : "Connect Gmail in Settings to sync your District confirmations & Ticketnew charges PDFs, or upload an event PDF."
            }
            actionLabel={
              monthBounds
                ? "View All Time"
                : authStatus?.connected
                  ? "Upload Event PDF"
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
              monthBounds ? "Upload Event PDF" : "All Overview"
            }
            secondaryActionHref={monthBounds ? undefined : "/"}
            onSecondaryAction={
              monthBounds ? () => pdfInputRef.current?.click() : undefined
            }
          />
        ) : (
          <>
            {/* Band 2: Spend by Category & Cost Split | Convenience Fee Analysis */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <EventsBreakdownCard
                spendByType={spendByType}
                costSplit={eventsStats?.cost_split}
                eventsInsights={eventsInsights}
                totalDiscounts={eventsStats?.total_discounts ?? 0}
                totalHiddenFees={eventsStats?.total_hidden_fees ?? 0}
                netFeeImpact={eventsStats?.net_fee_impact ?? 0}
                selectedEventType={selectedEventType}
                onSelectEventType={handleSelectEventType}
                baseColor={accentColor}
                isLoading={isStatsLoading}
              />

              <ConvenienceFeeCard
                eventsInsights={eventsInsights}
                selectedBillId={drawerBillId ?? expandedBillId}
                onSelectBooking={(billId) => {
                  setExpandedBillId(billId);
                  setDrawerBillId(billId);
                  setDrawerOpen(true);
                }}
                isLoading={isStatsLoading}
              />
            </div>

            {/* Band 3: Top Venues | Events Spend Trend */}
            <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <TopVenuesCard
                venues={topVenues}
                selectedVenue={selectedVenue}
                onSelectVenue={handleSelectVenue}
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
                    ? "Daily event spend vs convenience fees for the selected month"
                    : "Monthly event spend vs convenience fees — click a bar to drill into that month"
                }
                primaryColor={accentColor}
                feesColor={timelineFeesColor}
                primaryLabel="Tickets & F&B"
                emptyMessage="No event timeline data recorded for this timeframe yet."
              />
            </div>

            {/* Band 4: Event Timeline (Chronological list with expandable booking cards) */}
            <Card id="events-timeline">
              <CardHeader className="flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base font-semibold">
                    <CalendarDays className="h-4 w-4 text-muted-foreground" />
                    <span>Event timeline</span>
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
                    Chronological bookings with venue, seats &amp; showtime —
                    click any card to expand tickets, fees &amp; PDFs
                  </CardDescription>
                </div>

                <div className="flex flex-wrap items-center gap-2 xl:shrink-0">
                  <div className="relative w-full sm:w-60">
                    <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      value={searchInput}
                      onChange={(e) => {
                        setSearchInput(e.target.value);
                        setPage(1);
                      }}
                      placeholder="Search event, venue, seats…"
                      aria-label="Search event bookings"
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
                      variant={sortOption === "latest" ? "secondary" : "ghost"}
                      onClick={() => {
                        setSortOption("latest");
                        setPage(1);
                      }}
                    >
                      Latest
                    </Button>
                    <Button
                      type="button"
                      size="xs"
                      variant={sortOption === "earliest" ? "secondary" : "ghost"}
                      onClick={() => {
                        setSortOption("earliest");
                        setPage(1);
                      }}
                    >
                      Earliest
                    </Button>
                    <Button
                      type="button"
                      size="xs"
                      variant={sortOption === "highest" ? "secondary" : "ghost"}
                      onClick={() => {
                        setSortOption("highest");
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
                {hasActiveFilters && (
                  <div className="flex flex-wrap items-center gap-2">
                    {selectedEventType && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectEventType(null)}
                        className="gap-1"
                      >
                        <span>
                          Category: {formatEventTypeLabel(selectedEventType)}
                        </span>
                        <X className="h-3 w-3" />
                      </Button>
                    )}
                    {selectedVenue && (
                      <Button
                        type="button"
                        variant="secondary"
                        size="xs"
                        onClick={() => handleSelectVenue(null)}
                        className="gap-1"
                      >
                        <span>Venue: {selectedVenue}</span>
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
                      onClick={handleClearFilters}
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
                      "Unable to load event bookings from backend."
                    )}
                  </p>
                ) : !billsData || billsData.items.length === 0 ? (
                  <EmptyState
                    title={
                      needsAttentionOnly
                        ? "All event bookings have full breakdowns"
                        : "No event bookings match this filter"
                    }
                    description={
                      needsAttentionOnly
                        ? "There are no totals-only or flagged event bookings in this timeframe."
                        : "Try clearing the category, venue, search, or month filter."
                    }
                    actionLabel={
                      hasActiveFilters ? "Clear Filters" : "View All Time"
                    }
                    onAction={
                      hasActiveFilters
                        ? handleClearFilters
                        : () => handleSelectMonth("all")
                    }
                  />
                ) : (
                  <div className="space-y-4">
                    <div className="relative space-y-3 border-l-2 border-purple-200/80 pl-4 dark:border-purple-900/60">
                      {billsData.items.map((bill) => {
                        const isExpanded = expandedBillId === bill.id;
                        return (
                          <div key={bill.id} className="relative">
                            <span
                              className="absolute top-5 -left-[22px] h-2.5 w-2.5 rounded-full border-2 border-background ring-1 ring-purple-300 dark:ring-purple-700"
                              style={{ backgroundColor: accentColor }}
                              aria-hidden="true"
                            />
                            <EventBookingCard
                              bill={bill}
                              expanded={isExpanded}
                              selected={drawerOpen && drawerBillId === bill.id}
                              onToggleExpand={(id) =>
                                setExpandedBillId((prev) =>
                                  prev === id ? null : id
                                )
                              }
                              onOpenDrawer={(id) => {
                                setDrawerBillId(id);
                                setDrawerOpen(true);
                              }}
                            />
                          </div>
                        );
                      })}
                    </div>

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
