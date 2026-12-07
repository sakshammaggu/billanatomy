"use client";

import { EmptyState } from "@/components/dashboard";
import {
  AppShell,
  ComingSoonServiceState,
  ServiceSubsectionBar,
} from "@/components/layout";
import { RidesDashboardView } from "@/components/rides/RidesDashboardView";
import { getServiceMeta } from "@/lib/constants";

interface RidesServiceRouteViewProps {
  rawService: string;
}

export function RidesServiceRouteView({
  rawService,
}: RidesServiceRouteViewProps) {
  const normalized = rawService.trim().toLowerCase();
  const serviceMeta = getServiceMeta(normalized);

  if (!serviceMeta || serviceMeta.vertical !== "rides") {
    return (
      <AppShell title="Rides" subtitle="Uber (active) · Rapido (Soon)">
        <div className="space-y-6">
          <ServiceSubsectionBar vertical="rides" />
          <EmptyState
            title="Rides provider not found"
            description={`"${rawService}" is not a configured Rides provider. Choose Uber or view All Rides.`}
            actionLabel="Open Uber"
            actionHref="/rides/uber"
            secondaryActionLabel="All Rides"
            secondaryActionHref="/rides"
          />
        </div>
      </AppShell>
    );
  }

  if (serviceMeta.status === "coming_soon") {
    return (
      <AppShell
        title={`Rides · ${serviceMeta.label}`}
        subtitle={`Wave ${serviceMeta.rolloutWave} provider · Coming soon`}
      >
        <div className="space-y-6">
          <ServiceSubsectionBar
            vertical="rides"
            activeService={serviceMeta.id}
          />
          <ComingSoonServiceState service={serviceMeta} />
        </div>
      </AppShell>
    );
  }

  return <RidesDashboardView activeService={serviceMeta.id} />;
}
