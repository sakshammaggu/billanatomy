"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  Mail,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useSWRConfig } from "swr";

import { ConnectGmailButton } from "@/components/auth/ConnectGmailButton";
import { DisconnectGmailDialog } from "@/components/auth/DisconnectGmailDialog";
import { GoogleBrandMark } from "@/components/auth/GoogleBrandMark";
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
  useSyncStatus,
} from "@/hooks";
import { getApiErrorMessage, triggerGmailSync } from "@/lib/api";
import { formatBillDate, formatRelativeTime } from "@/lib/utils";

interface GmailConnectionCardProps {
  compact?: boolean;
}

export function GmailConnectionCard({ compact = false }: GmailConnectionCardProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const wasSyncingRef = useRef(false);
  const [actionError, setActionError] = useState("");
  const [actionNotice, setActionNotice] = useState("");
  const [isTriggeringSync, setIsTriggeringSync] = useState(false);

  const {
    data: authStatus,
    isLoading,
    isValidating,
    error,
    mutate,
  } = useAuthStatus();
  const {
    data: syncStatus,
    isValidating: isSyncValidating,
    mutate: mutateSyncStatus,
  } = useSyncStatus({
    onSuccess: (latest) => {
      if (latest.is_syncing) {
        wasSyncingRef.current = true;
        return;
      }
      if (!wasSyncingRef.current) {
        return;
      }
      wasSyncingRef.current = false;
      void mutate();
      void mutateGlobal(SYSTEM_STATUS_SWR_KEY);
      void mutateGlobal(isBillsCacheKey);

      const state = latest.sync_state;
      if (state?.status === "error" && state.last_error) {
        setActionNotice("");
        setActionError(state.last_error);
      } else if (state) {
        const processed = state.current_run_processed ?? 0;
        const skipped = state.current_run_skipped ?? 0;
        const failed = state.current_run_failed ?? 0;
        setActionError("");
        setActionNotice(
          `Gmail sync complete: ${processed} processed, ${skipped} skipped${failed > 0 ? `, ${failed} failed` : ""}.`
        );
      }
    },
  });

  const isSyncBusy = isTriggeringSync || Boolean(syncStatus?.is_syncing);

  const handleRefreshStatus = async () => {
    await Promise.all([mutate(), mutateSyncStatus()]);
  };

  const handleDisconnected = async (message: string) => {
    wasSyncingRef.current = false;
    setActionNotice(message);
    await Promise.all([
      mutate(),
      mutateSyncStatus(),
      mutateGlobal(SYSTEM_STATUS_SWR_KEY),
    ]);
  };

  const handleTriggerSync = async (fullUpgrade = false) => {
    if (isSyncBusy) {
      return;
    }
    setActionError("");
    setActionNotice("");
    setIsTriggeringSync(true);
    try {
      const result = await triggerGmailSync(
        fullUpgrade
          ? {
              background: true,
              force_full_backfill: true,
              upgrade_incomplete: true,
              retry_failed: true,
            }
          : { background: true }
      );
      wasSyncingRef.current = true;
      setActionNotice(result.message);
      await mutateSyncStatus();
    } catch (err) {
      setActionError(getApiErrorMessage(err, "Failed to sync Gmail inbox."));
      await mutateSyncStatus();
    } finally {
      setIsTriggeringSync(false);
    }
  };

  const renderStatusBadge = () => {
    if (isLoading) {
      return <Skeleton className="h-5 w-24 rounded-full" />;
    }
    if (error || !authStatus) {
      return (
        <Badge
          variant="outline"
          className="border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          Status Unavailable
        </Badge>
      );
    }
    if (!authStatus.configured) {
      return (
        <Badge
          variant="outline"
          className="border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
        >
          Setup Required
        </Badge>
      );
    }
    if (authStatus.needs_reauth) {
      return (
        <Badge
          variant="outline"
          className="border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
        >
          Needs Reconnect
        </Badge>
      );
    }
    if (authStatus.connected) {
      return (
        <Badge
          variant="outline"
          className="border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
        >
          Connected
        </Badge>
      );
    }
    return <Badge variant="secondary">Not Connected</Badge>;
  };

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-border bg-muted/40">
            <GoogleBrandMark className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle>Gmail Receipt Source</CardTitle>
              {renderStatusBadge()}
            </div>
            <CardDescription className="mt-1">
              Read-only OAuth2 access (
              <code className="font-mono text-xs">gmail.readonly</code>) with
              Fernet-encrypted refresh tokens at rest.
            </CardDescription>
          </div>
        </div>

        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={() => void handleRefreshStatus()}
          disabled={isValidating || isSyncValidating}
          aria-label="Refresh Gmail connection status"
        >
          <RefreshCw
            className={`h-4 w-4 ${isValidating || isSyncValidating ? "animate-spin" : ""}`}
          />
        </Button>
      </CardHeader>

      <Separator />

      <CardContent className="space-y-4 pt-4">
        {actionError && (
          <div className="flex items-start gap-2.5 rounded-lg border border-red-200 bg-red-50/70 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300">
            <XCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{actionError}</span>
          </div>
        )}

        {actionNotice && !actionError && (
          <div className="flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{actionNotice}</span>
          </div>
        )}

        {isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-5 w-72" />
            <Skeleton className="h-4 w-56" />
            <Skeleton className="h-10 w-44" />
          </div>
        ) : error || !authStatus ? (
          <div className="flex flex-col gap-3 rounded-lg border border-red-200 bg-red-50/70 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/30 dark:text-red-300 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-2.5">
              <XCircle className="mt-0.5 h-5 w-5 shrink-0" />
              <div>
                <p className="font-medium">Unable to load Gmail status</p>
                <p className="mt-0.5 text-xs opacity-90">
                  {getApiErrorMessage(
                    error,
                    "Ensure FastAPI and MongoDB are running and retry."
                  )}
                </p>
              </div>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void mutate()}
            >
              Retry
            </Button>
          </div>
        ) : !authStatus.configured ? (
          <div className="space-y-3">
            <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50/70 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
              <div>
                <p className="font-medium">Google OAuth credentials not configured</p>
                <p className="mt-1 text-xs opacity-90">
                  Set{" "}
                  <code className="font-mono">BILLANATOMY_GOOGLE_CLIENT_ID</code>,{" "}
                  <code className="font-mono">
                    BILLANATOMY_GOOGLE_CLIENT_SECRET
                  </code>
                  , and{" "}
                  <code className="font-mono">
                    BILLANATOMY_GOOGLE_REDIRECT_URI
                  </code>{" "}
                  in <code className="font-mono">.env</code> and restart the
                  backend server.
                </p>
              </div>
            </div>
            <ConnectGmailButton disabled onError={setActionError} />
          </div>
        ) : authStatus.connected ? (
          <div className="space-y-4">
            <div className="flex flex-col gap-4 rounded-lg border border-emerald-200/80 bg-emerald-50/50 p-4 dark:border-emerald-900/70 dark:bg-emerald-950/20 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0 space-y-1">
                <div className="flex items-center gap-2 text-sm font-medium text-foreground">
                  <Mail className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                  <span className="truncate">{authStatus.email}</span>
                </div>
                <p className="text-xs text-muted-foreground">
                  {syncStatus?.is_syncing && syncStatus.sync_state ? (
                    (syncStatus.sync_state.current_run_total ?? 0) === 0 ? (
                      "Fetching matching Wave 1 messages from Gmail…"
                    ) : (
                      <>
                        Syncing inbox:{" "}
                        {(syncStatus.sync_state.current_run_processed ?? 0) +
                          (syncStatus.sync_state.current_run_skipped ?? 0) +
                          (syncStatus.sync_state.current_run_failed ?? 0)}
                        /{syncStatus.sync_state.current_run_total} checked (
                        {syncStatus.sync_state.current_run_processed ?? 0} stored,{" "}
                        {syncStatus.sync_state.current_run_skipped ?? 0} skipped)
                      </>
                    )
                  ) : (
                    <>
                      Last synced:{" "}
                      {authStatus.last_synced
                        ? `${formatRelativeTime(authStatus.last_synced)} (${formatBillDate(authStatus.last_synced)})`
                        : "Never synced yet — click Sync Now to fetch Wave 1 receipts"}
                    </>
                  )}
                </p>
                {syncStatus && syncStatus.email_counts.total > 0 && (
                  <p className="text-xs text-muted-foreground">
                    Ledger: {syncStatus.email_counts.total} evaluated ·{" "}
                    {syncStatus.email_counts.pending} awaiting parser ·{" "}
                    {syncStatus.email_counts.processed} parsed ·{" "}
                    {syncStatus.email_counts.with_pdf} with PDF
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  onClick={() => void handleTriggerSync(false)}
                  disabled={isSyncBusy}
                  className="gap-1.5"
                >
                  {isSyncBusy ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  <span>{isSyncBusy ? "Syncing…" : "Sync Now"}</span>
                </Button>
                {!compact && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void handleTriggerSync(true)}
                    disabled={isSyncBusy}
                    className="gap-1.5"
                    title="Re-scan inbox history and upgrade totals-only or missing-item bills"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>Full Re-sync</span>
                  </Button>
                )}
                {compact && (
                  <Button asChild variant="outline" size="sm" className="gap-1.5">
                    <Link href="/settings">
                      <span>Manage</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Link>
                  </Button>
                )}
                <DisconnectGmailDialog
                  email={authStatus.email}
                  onDisconnected={handleDisconnected}
                  onError={setActionError}
                />
              </div>
            </div>

            {!compact && (
              <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <ShieldCheck className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                <span>
                  Connected{" "}
                  {authStatus.connected_at
                    ? formatBillDate(authStatus.connected_at, "MMM d, yyyy 'at' h:mm a")
                    : "recently"}
                </span>
                <span>·</span>
                <span>
                  Scope:{" "}
                  <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-[11px]">
                    gmail.readonly
                  </code>
                </span>
                {syncStatus && (
                  <>
                    <span>·</span>
                    <span>
                      Active Wave 1 services: {syncStatus.active_services.length} (
                      {syncStatus.known_senders_count} senders)
                    </span>
                  </>
                )}
              </div>
            )}
          </div>
        ) : authStatus.needs_reauth ? (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50/70 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
              <div>
                <p className="font-medium">
                  Gmail authorization needs to be reconnected
                </p>
                <p className="mt-1 text-xs opacity-90">
                  Access for{" "}
                  <span className="font-medium">
                    {authStatus.email ?? "your Google account"}
                  </span>{" "}
                  expired, was revoked, or cannot be decrypted with the current
                  key. Reconnect or disconnect below.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <ConnectGmailButton
                label="Reconnect Gmail"
                onError={setActionError}
              />
              <DisconnectGmailDialog
                email={authStatus.email}
                onDisconnected={handleDisconnected}
                onError={setActionError}
              />
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-1 text-sm">
              <p className="font-medium text-foreground">
                Connect your Gmail inbox to scan bills and receipts
              </p>
              <p className="text-xs text-muted-foreground">
                BillAnatomy requests read-only access and stores your refresh
                token encrypted in MongoDB. We never send, edit, or delete
                emails.
              </p>
            </div>

            <div className="flex shrink-0 items-center gap-2">
              <ConnectGmailButton onError={setActionError} />
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
