"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { Loader2, Mail, Menu, Moon, RefreshCw, Sun } from "lucide-react";
import { useSWRConfig } from "swr";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import {
  AUTH_STATUS_SWR_KEY,
  SYSTEM_STATUS_SWR_KEY,
  isBillsCacheKey,
  useAuthStatus,
  useHealth,
  useSyncStatus,
} from "@/hooks";
import { triggerGmailSync } from "@/lib/api";
import { cn, formatRelativeTime } from "@/lib/utils";

interface HeaderProps {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  onOpenMobileMenu: () => void;
}

export function Header({
  title,
  subtitle,
  actions,
  onOpenMobileMenu,
}: HeaderProps) {
  const { mutate: mutateGlobal } = useSWRConfig();
  const { data: health, isLoading, isValidating, error, mutate } = useHealth();
  const { data: authStatus } = useAuthStatus();
  const wasSyncingRef = useRef(false);
  const [isTriggeringSync, setIsTriggeringSync] = useState(false);
  const [isDark, setIsDark] = useState(false);

  const { data: syncStatus, mutate: mutateSyncStatus } = useSyncStatus({
    onSuccess: (latest) => {
      if (latest.is_syncing) {
        wasSyncingRef.current = true;
        return;
      }
      if (!wasSyncingRef.current) {
        return;
      }
      wasSyncingRef.current = false;
      void mutateGlobal(AUTH_STATUS_SWR_KEY);
      void mutateGlobal(SYSTEM_STATUS_SWR_KEY);
      void mutateGlobal(isBillsCacheKey);
    },
  });

  const isGmailConnected = Boolean(authStatus?.connected);
  const isSyncBusy = isTriggeringSync || Boolean(syncStatus?.is_syncing);

  const toggleTheme = () => {
    const root = document.documentElement;
    const nextDark = !root.classList.contains("dark");
    root.classList.toggle("dark", nextDark);
    setIsDark(nextDark);
  };

  const handleHeaderSync = async () => {
    if (isSyncBusy || !isGmailConnected) {
      return;
    }
    setIsTriggeringSync(true);
    try {
      await triggerGmailSync({ background: true });
      wasSyncingRef.current = true;
      await mutateSyncStatus();
    } catch {
      await mutateSyncStatus();
    } finally {
      setIsTriggeringSync(false);
    }
  };

  const renderStatusBadge = () => {
    if (isLoading) {
      return (
        <Badge variant="secondary" className="hidden text-xs sm:inline-flex">
          Checking API…
        </Badge>
      );
    }

    if (error || !health) {
      return (
        <Badge
          variant="outline"
          className="border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          API Offline
        </Badge>
      );
    }

    if (health.status === "healthy") {
      return (
        <Badge
          variant="outline"
          className="hidden border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300 sm:inline-flex"
        >
          API &amp; DB Connected
        </Badge>
      );
    }

    return (
      <Badge
        variant="outline"
        className="border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300"
      >
        DB Disconnected
      </Badge>
    );
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border bg-card/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-card/80 sm:px-6">
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <Button
          variant="ghost"
          size="icon"
          className="shrink-0 md:hidden"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
        >
          <Menu className="h-5 w-5" />
        </Button>
        <div className="min-w-0">
          <h1 className="truncate text-lg font-semibold tracking-tight text-foreground sm:text-xl">
            {title}
          </h1>
          {subtitle && (
            <p className="hidden truncate text-xs text-muted-foreground sm:block">
              {subtitle}
            </p>
          )}
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
        {actions}

        {renderStatusBadge()}

        {isGmailConnected ? (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void handleHeaderSync()}
                disabled={isSyncBusy}
                aria-label="Sync Gmail receipts"
                className="gap-1.5"
              >
                {isSyncBusy ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <RefreshCw className="h-3.5 w-3.5" />
                )}
                <span className="hidden sm:inline">
                  {isSyncBusy ? "Syncing…" : "Sync"}
                </span>
              </Button>
            </TooltipTrigger>
            <TooltipContent side="bottom">
              {isSyncBusy
                ? "Gmail sync in progress…"
                : authStatus?.last_synced
                  ? `Last synced ${formatRelativeTime(authStatus.last_synced)}`
                  : "Sync Gmail receipts now"}
            </TooltipContent>
          </Tooltip>
        ) : (
          <Tooltip>
            <TooltipTrigger asChild>
              <Button asChild variant="outline" size="sm" className="gap-1.5">
                <Link href="/settings">
                  <Mail className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Connect Gmail</span>
                </Link>
              </Button>
            </TooltipTrigger>
            <TooltipContent side="bottom">
              Connect Gmail in Settings to sync receipts
            </TooltipContent>
          </Tooltip>
        )}

        <Tooltip>
          <TooltipTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              onClick={() => void mutate()}
              disabled={isValidating}
              aria-label="Refresh backend health"
            >
              <RefreshCw
                className={cn("h-4 w-4", isValidating && "animate-spin")}
              />
            </Button>
          </TooltipTrigger>
          <TooltipContent side="bottom">Check backend health</TooltipContent>
        </Tooltip>

        <Button
          variant="ghost"
          size="icon"
          onClick={toggleTheme}
          aria-label={isDark ? "Switch to light mode" : "Switch to dark mode"}
        >
          {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </Button>
      </div>
    </header>
  );
}
