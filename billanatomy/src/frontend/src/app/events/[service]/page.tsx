import { Suspense } from "react";

import { PageSkeleton } from "@/components/dashboard";
import { EventsServiceRouteView } from "@/components/events";
import { AppShell } from "@/components/layout";

export function generateStaticParams() {
  return [{ service: "district" }, { service: "bookmyshow" }];
}

async function EventsServiceResolver({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  const { service } = await params;
  return <EventsServiceRouteView rawService={service} />;
}

export default function EventsServicePage({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  return (
    <Suspense
      fallback={
        <AppShell
          title="Events"
          subtitle="Loading events provider analytics…"
        >
          <PageSkeleton variant="vertical" />
        </AppShell>
      }
    >
      <EventsServiceResolver params={params} />
    </Suspense>
  );
}
