"use client";

import { EmptyState } from "@/components/dashboard";
import { FoodDashboardView } from "@/components/food/FoodDashboardView";
import {
  AppShell,
  ComingSoonServiceState,
  ServiceSubsectionBar,
} from "@/components/layout";
import { getServiceMeta } from "@/lib/constants";

interface FoodServiceRouteViewProps {
  rawService: string;
}

export function FoodServiceRouteView({ rawService }: FoodServiceRouteViewProps) {
  const normalized = rawService.trim().toLowerCase();
  const serviceMeta = getServiceMeta(normalized);

  if (!serviceMeta || serviceMeta.vertical !== "food") {
    return (
      <AppShell
        title="Food"
        subtitle="Zomato (active) · Swiggy (Soon)"
      >
        <div className="space-y-6">
          <ServiceSubsectionBar vertical="food" />
          <EmptyState
            title="Food provider not found"
            description={`"${rawService}" is not a configured Food provider. Choose Zomato or view All Food orders.`}
            actionLabel="Open Zomato"
            actionHref="/food/zomato"
            secondaryActionLabel="All Food"
            secondaryActionHref="/food"
          />
        </div>
      </AppShell>
    );
  }

  if (serviceMeta.status === "coming_soon") {
    return (
      <AppShell
        title={`Food · ${serviceMeta.label}`}
        subtitle={`Wave ${serviceMeta.rolloutWave} provider · Coming soon`}
      >
        <div className="space-y-6">
          <ServiceSubsectionBar
            vertical="food"
            activeService={serviceMeta.id}
          />
          <ComingSoonServiceState service={serviceMeta} />
        </div>
      </AppShell>
    );
  }

  return <FoodDashboardView activeService={serviceMeta.id} />;
}
