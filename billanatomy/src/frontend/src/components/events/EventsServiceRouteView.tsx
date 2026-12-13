"use client";

import { EmptyState } from "@/components/dashboard";
import { EventsDashboardView } from "@/components/events/EventsDashboardView";
import {
  AppShell,
  ComingSoonServiceState,
  ServiceSubsectionBar,
} from "@/components/layout";
import { getServiceMeta } from "@/lib/constants";

interface EventsServiceRouteViewProps {
  rawService: string;
}

export function EventsServiceRouteView({
  rawService,
}: EventsServiceRouteViewProps) {
  const normalized = rawService.trim().toLowerCase();
  const serviceMeta = getServiceMeta(normalized);

  if (!serviceMeta || serviceMeta.vertical !== "events") {
    return (
      <AppShell
        title="Events"
        subtitle="District (active) · BookMyShow (Soon)"
      >
        <div className="space-y-6">
          <ServiceSubsectionBar vertical="events" />
          <EmptyState
            title="Events provider not found"
            description={`"${rawService}" is not a configured Events provider. Choose District or view All Events bookings.`}
            actionLabel="Open District"
            actionHref="/events/district"
            secondaryActionLabel="All Events"
            secondaryActionHref="/events"
          />
        </div>
      </AppShell>
    );
  }

  if (serviceMeta.status === "coming_soon") {
    return (
      <AppShell
        title={`Events · ${serviceMeta.label}`}
        subtitle={`Wave ${serviceMeta.rolloutWave} provider · Coming soon`}
      >
        <div className="space-y-6">
          <ServiceSubsectionBar
            vertical="events"
            activeService={serviceMeta.id}
          />
          <ComingSoonServiceState service={serviceMeta} />
        </div>
      </AppShell>
    );
  }

  return <EventsDashboardView activeService={serviceMeta.id} />;
}
