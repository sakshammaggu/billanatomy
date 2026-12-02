"use client";

import Link from "next/link";
import { ArrowRight, RefreshCw } from "lucide-react";

import { GmailConnectionCard } from "@/components/auth";
import { AppShell } from "@/components/layout";
import { LiveServicesGrid } from "@/components/status";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { useSystemStatus } from "@/hooks";
import { getApiErrorMessage } from "@/lib/api";

export default function SettingsPage() {
  const {
    data: systemStatus,
    isLoading,
    isValidating,
    error,
    mutate,
  } = useSystemStatus();

  const services = systemStatus?.services.filter(
    (service) => service.id !== "other"
  );

  return (
    <AppShell
      title="Settings"
      subtitle="Connected email sources and live supported service catalog"
    >
      <div className="space-y-6">
        <section aria-labelledby="connected-sources-heading" className="space-y-3">
          <div>
            <h2
              id="connected-sources-heading"
              className="text-base font-semibold tracking-tight"
            >
              Connected Sources
            </h2>
            <p className="text-sm text-muted-foreground">
              Authorize your Gmail inbox so BillAnatomy can scan order receipts
              and invoices in upcoming sync runs.
            </p>
          </div>
          <GmailConnectionCard />
        </section>

        <section aria-labelledby="supported-services-heading">
          <Card>
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div>
                <CardTitle id="supported-services-heading">
                  Live Service &amp; Parser Registry
                </CardTitle>
                <CardDescription>
                  Fetched dynamically from backend{" "}
                  <code className="font-mono text-xs">GET /api/status</code>{" "}
                  (rollout wave, parser module detection, and live bill counts).
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  onClick={() => void mutate()}
                  disabled={isValidating}
                  aria-label="Refresh service registry status"
                >
                  <RefreshCw
                    className={`h-4 w-4 ${isValidating ? "animate-spin" : ""}`}
                  />
                </Button>
                <Button asChild variant="outline" size="sm" className="gap-1.5">
                  <Link href="/status">
                    <span>Full Status</span>
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </Button>
              </div>
            </CardHeader>
            <Separator />
            <CardContent className="pt-4">
              {error ? (
                <p className="text-sm text-destructive">
                  {getApiErrorMessage(
                    error,
                    "Unable to load live service status from backend."
                  )}
                </p>
              ) : (
                <LiveServicesGrid services={services} isLoading={isLoading} />
              )}
            </CardContent>
          </Card>
        </section>
      </div>
    </AppShell>
  );
}
