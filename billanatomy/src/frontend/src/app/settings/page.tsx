"use client";

import { GmailConnectionCard } from "@/components/auth";
import { AppShell } from "@/components/layout";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { SERVICE_META, VERTICAL_META } from "@/lib/constants";

export default function SettingsPage() {
  const catalogServices = Object.values(SERVICE_META).filter(
    (service) => service.id !== "other"
  );

  return (
    <AppShell
      title="Settings"
      subtitle="Connected email sources and supported service rollout status"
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
            <CardHeader>
              <CardTitle id="supported-services-heading">
                Supported Services Registry
              </CardTitle>
              <CardDescription>
                Wave 1 providers are active in the sync &amp; subsection
                catalog; Wave 2 providers launch with dedicated parsers.
              </CardDescription>
            </CardHeader>
            <Separator />
            <CardContent className="pt-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {catalogServices.map((service) => {
                  const vertical = VERTICAL_META[service.vertical];
                  const isActive = service.status === "active";
                  return (
                    <div
                      key={service.id}
                      className="flex items-center justify-between rounded-lg border border-border bg-background px-3.5 py-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <span
                          className="h-3 w-3 shrink-0 rounded-full border border-black/10"
                          style={{ backgroundColor: service.color }}
                        />
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">
                            {service.label}
                          </p>
                          <p className="truncate text-xs text-muted-foreground">
                            {vertical.label} · Wave {service.rolloutWave}
                          </p>
                        </div>
                      </div>
                      <Badge
                        variant="outline"
                        className={
                          isActive
                            ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300"
                            : "text-muted-foreground"
                        }
                      >
                        {isActive ? "Active" : "Soon"}
                      </Badge>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>
        </section>
      </div>
    </AppShell>
  );
}
