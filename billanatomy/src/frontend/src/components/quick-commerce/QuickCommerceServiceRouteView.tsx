"use client";

import { EmptyState } from "@/components/dashboard";
import {
  AppShell,
  ComingSoonServiceState,
  ServiceSubsectionBar,
} from "@/components/layout";
import { QuickCommerceDashboardView } from "@/components/quick-commerce/QuickCommerceDashboardView";
import { getServiceMeta } from "@/lib/constants";

interface QuickCommerceServiceRouteViewProps {
  rawService: string;
}

export function QuickCommerceServiceRouteView({
  rawService,
}: QuickCommerceServiceRouteViewProps) {
  const normalized = rawService.trim().toLowerCase();
  const serviceMeta = getServiceMeta(normalized);

  if (!serviceMeta || serviceMeta.vertical !== "quick_commerce") {
    return (
      <AppShell
        title="Quick Commerce"
        subtitle="Blinkit (active) · Instant grocery analytics"
      >
        <div className="space-y-6">
          <ServiceSubsectionBar vertical="quick_commerce" />
          <EmptyState
            title="Quick Commerce provider not found"
            description={`"${rawService}" is not a configured Quick Commerce provider. Choose Blinkit or view All Quick Commerce orders.`}
            actionLabel="Open Blinkit"
            actionHref="/quick-commerce/blinkit"
            secondaryActionLabel="All Quick Commerce"
            secondaryActionHref="/quick-commerce"
          />
        </div>
      </AppShell>
    );
  }

  if (serviceMeta.status === "coming_soon") {
    return (
      <AppShell
        title={`Quick Commerce · ${serviceMeta.label}`}
        subtitle={`Wave ${serviceMeta.rolloutWave} provider · Coming soon`}
      >
        <div className="space-y-6">
          <ServiceSubsectionBar
            vertical="quick_commerce"
            activeService={serviceMeta.id}
          />
          <ComingSoonServiceState service={serviceMeta} />
        </div>
      </AppShell>
    );
  }

  return <QuickCommerceDashboardView activeService={serviceMeta.id} />;
}
