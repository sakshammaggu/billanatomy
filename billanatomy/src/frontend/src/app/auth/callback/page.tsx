"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Loader2,
  Mail,
  Settings,
  XCircle,
} from "lucide-react";
import { useSWRConfig } from "swr";

import { ConnectGmailButton } from "@/components/auth";
import { AppShell } from "@/components/layout";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { AUTH_STATUS_SWR_KEY, useAuthStatus } from "@/hooks";
import { exchangeGoogleAuthCode, getApiErrorMessage } from "@/lib/api";
import type { AuthStatus } from "@/types";

const inflightExchanges = new Map<string, Promise<AuthStatus>>();

function runSingleFlightExchange(code: string, state: string): Promise<AuthStatus> {
  const existing = inflightExchanges.get(state);
  if (existing) {
    return existing;
  }
  const promise = exchangeGoogleAuthCode(code, state);
  inflightExchanges.set(state, promise);
  return promise;
}

function AuthCallbackContent() {
  const searchParams = useSearchParams();
  const { mutate: mutateGlobal } = useSWRConfig();
  const { data: authStatus, isLoading: isStatusLoading, mutate } = useAuthStatus();

  const statusParam = searchParams.get("status");
  const reasonParam = searchParams.get("reason");
  const messageParam = searchParams.get("message");
  const codeParam = searchParams.get("code");
  const stateParam = searchParams.get("state");
  const googleErrorParam = searchParams.get("error");
  const googleErrorDescParam = searchParams.get("error_description");

  const needsSpaExchange = Boolean(codeParam && stateParam && !statusParam);

  const [exchangeOutcome, setExchangeOutcome] = useState<{
    state: "idle" | "exchanging" | "success" | "error";
    email?: string | null;
    errorMessage?: string;
  }>(() => ({
    state: needsSpaExchange ? "exchanging" : "idle",
  }));

  useEffect(() => {
    if (statusParam === "success") {
      void mutateGlobal(AUTH_STATUS_SWR_KEY);
      return;
    }

    if (!codeParam || !stateParam || statusParam) {
      return;
    }

    let cancelled = false;
    runSingleFlightExchange(codeParam, stateParam)
      .then((result) => {
        if (cancelled) {
          return;
        }
        void mutate(result, { revalidate: false });
        setExchangeOutcome({ state: "success", email: result.email });
      })
      .catch((err) => {
        if (cancelled) {
          return;
        }
        setExchangeOutcome({
          state: "error",
          errorMessage: getApiErrorMessage(
            err,
            "Failed to complete Google OAuth exchange."
          ),
        });
      });

    return () => {
      cancelled = true;
    };
  }, [codeParam, stateParam, statusParam, mutate, mutateGlobal]);

  const effectiveStatus = (() => {
    if (statusParam === "success") return "success";
    if (statusParam === "cancelled") return "cancelled";
    if (statusParam === "error") return "error";
    if (googleErrorParam === "access_denied") return "cancelled";
    if (googleErrorParam) return "error";
    if (needsSpaExchange) return exchangeOutcome.state;
    return "invalid";
  })();

  const connectedEmail = exchangeOutcome.email ?? authStatus?.email ?? null;
  const errorMessage =
    exchangeOutcome.errorMessage ||
    messageParam ||
    googleErrorDescParam ||
    (googleErrorParam
      ? `Google returned an authorization error (${googleErrorParam}).`
      : null) ||
    (reasonParam === "invalid_state"
      ? "The OAuth session expired or was already used. Please try connecting again."
      : null) ||
    "Unable to complete Gmail connection.";

  return (
    <div className="mx-auto max-w-xl py-8">
      <Card>
        {effectiveStatus === "exchanging" ? (
          <>
            <CardHeader>
              <div className="flex items-center gap-3">
                <Loader2 className="h-6 w-6 animate-spin text-primary" />
                <div>
                  <CardTitle>Completing Gmail Connection</CardTitle>
                  <CardDescription>
                    Verifying authorization code and storing encrypted tokens…
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <Skeleton className="h-4 w-3/4" />
              <Skeleton className="h-4 w-1/2" />
            </CardContent>
          </>
        ) : effectiveStatus === "success" ? (
          <>
            <CardHeader>
              <div className="flex items-start gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
                  <CheckCircle2 className="h-5 w-5" />
                </div>
                <div>
                  <CardTitle>Gmail Connected Successfully</CardTitle>
                  <CardDescription className="mt-1">
                    Your refresh token is encrypted with Fernet and saved safely
                    in MongoDB.
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="flex items-center gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-sm text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-200">
                <Mail className="h-4 w-4 shrink-0" />
                {isStatusLoading && !connectedEmail ? (
                  <Skeleton className="h-4 w-48" />
                ) : (
                  <span className="font-medium">
                    {connectedEmail ?? "Connected Gmail account"}
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <Button asChild>
                  <Link href="/settings" className="gap-2">
                    <Settings className="h-4 w-4" />
                    <span>Open Settings</span>
                  </Link>
                </Button>
                <Button asChild variant="outline">
                  <Link href="/" className="gap-2">
                    <span>Back to Overview</span>
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </Button>
              </div>
            </CardContent>
          </>
        ) : effectiveStatus === "cancelled" ? (
          <>
            <CardHeader>
              <div className="flex items-start gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-700 dark:bg-amber-950 dark:text-amber-300">
                  <AlertTriangle className="h-5 w-5" />
                </div>
                <div>
                  <CardTitle>Gmail Authorization Cancelled</CardTitle>
                  <CardDescription className="mt-1">
                    You cancelled access on Google&apos;s consent screen. No
                    tokens were stored.
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-3">
              <ConnectGmailButton label="Try Connecting Again" />
              <Button asChild variant="outline">
                <Link href="/settings">Return to Settings</Link>
              </Button>
            </CardContent>
          </>
        ) : (
          <>
            <CardHeader>
              <div className="flex items-start gap-3">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300">
                  <XCircle className="h-5 w-5" />
                </div>
                <div>
                  <CardTitle>Could Not Connect Gmail</CardTitle>
                  <CardDescription className="mt-1">
                    {effectiveStatus === "invalid"
                      ? "No OAuth callback parameters were found in this URL."
                      : errorMessage}
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-3">
              <ConnectGmailButton label="Retry Gmail Connection" />
              <Button asChild variant="outline">
                <Link href="/settings">Go to Settings</Link>
              </Button>
            </CardContent>
          </>
        )}
      </Card>
    </div>
  );
}

function AuthCallbackFallback() {
  return (
    <div className="mx-auto max-w-xl py-8">
      <Card>
        <CardHeader>
          <Skeleton className="h-6 w-56" />
          <Skeleton className="h-4 w-72" />
        </CardHeader>
        <CardContent className="space-y-3">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-9 w-36" />
        </CardContent>
      </Card>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <AppShell
      title="Gmail Authorization"
      subtitle="Completing OAuth2 connection with Google"
    >
      <Suspense fallback={<AuthCallbackFallback />}>
        <AuthCallbackContent />
      </Suspense>
    </AppShell>
  );
}
