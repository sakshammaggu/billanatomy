import { Suspense } from "react";

import { PageSkeleton } from "@/components/dashboard";
import { FoodServiceRouteView } from "@/components/food";
import { AppShell } from "@/components/layout";

export function generateStaticParams() {
  return [{ service: "zomato" }, { service: "swiggy" }];
}

async function FoodServiceResolver({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  const { service } = await params;
  return <FoodServiceRouteView rawService={service} />;
}

export default function FoodServicePage({
  params,
}: {
  params: Promise<{ service: string }>;
}) {
  return (
    <Suspense
      fallback={
        <AppShell
          title="Food"
          subtitle="Loading food provider analytics…"
        >
          <PageSkeleton variant="vertical" />
        </AppShell>
      }
    >
      <FoodServiceResolver params={params} />
    </Suspense>
  );
}
