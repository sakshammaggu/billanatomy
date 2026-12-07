import { Suspense } from "react";

import { PageSkeleton } from "@/components/dashboard";
import { AppShell } from "@/components/layout";
import { RidesServiceRouteView } from "@/components/rides";

export function generateStaticParams() {
  return [{ service: "uber" }, { service: "rapido" }];
}

async function RidesServiceResolver({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  const { service } = await params;
  return <RidesServiceRouteView rawService={service} />;
}

export default function RidesServicePage({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  return (
    <Suspense
      fallback={
        <AppShell
          title="Rides"
          subtitle="Loading rides provider analytics…"
        >
          <PageSkeleton variant="vertical" />
        </AppShell>
      }
    >
      <RidesServiceResolver params={params} />
    </Suspense>
  );
}
