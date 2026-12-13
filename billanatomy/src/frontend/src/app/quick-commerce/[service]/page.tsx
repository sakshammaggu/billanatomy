import { Suspense } from "react";

import { PageSkeleton } from "@/components/dashboard";
import { AppShell } from "@/components/layout";
import { QuickCommerceServiceRouteView } from "@/components/quick-commerce";

export function generateStaticParams() {
  return [{ service: "blinkit" }];
}

async function QuickCommerceServiceResolver({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  const { service } = await params;
  return <QuickCommerceServiceRouteView rawService={service} />;
}

export default function QuickCommerceServicePage({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  return (
    <Suspense
      fallback={
        <AppShell
          title="Quick Commerce"
          subtitle="Loading quick commerce provider analytics…"
        >
          <PageSkeleton variant="vertical" />
        </AppShell>
      }
    >
      <QuickCommerceServiceResolver params={params} />
    </Suspense>
  );
}
