"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

import { FeatureStatusBadge } from "@/components/status/StatusBadges";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { isRouteReady } from "@/lib/constants";
import type { FeatureLiveStatus, FeatureOperationalState } from "@/types";

interface LiveFeaturesMatrixProps {
  features?: FeatureLiveStatus[];
  isLoading?: boolean;
}

const CATEGORIES: Array<{ id: string; label: string }> = [
  { id: "all", label: "All" },
  { id: "core", label: "Core" },
  { id: "ingestion", label: "Ingestion" },
  { id: "verticals", label: "Verticals" },
  { id: "analytics", label: "Analytics" },
  { id: "experience", label: "Experience" },
];

const STATUS_FILTERS: Array<{
  id: "all" | FeatureOperationalState;
  label: string;
}> = [
  { id: "all", label: "All States" },
  { id: "live", label: "Live" },
  { id: "partial", label: "In Progress" },
  { id: "planned", label: "Planned" },
  { id: "degraded", label: "Degraded" },
];

export function LiveFeaturesMatrix({
  features,
  isLoading = false,
}: LiveFeaturesMatrixProps) {
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState<
    "all" | FeatureOperationalState
  >("all");

  if (isLoading) {
    return (
      <div className="space-y-3">
        {Array.from({ length: 6 }).map((_, idx) => (
          <Skeleton key={idx} className="h-20 w-full rounded-xl" />
        ))}
      </div>
    );
  }

  if (!features || features.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No feature status reported by backend.
      </p>
    );
  }

  const filtered = features.filter((feat) => {
    if (categoryFilter !== "all" && feat.category !== categoryFilter) {
      return false;
    }
    if (statusFilter !== "all" && feat.status !== statusFilter) {
      return false;
    }
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {CATEGORIES.map((cat) => (
            <Button
              key={cat.id}
              type="button"
              size="xs"
              variant={categoryFilter === cat.id ? "default" : "outline"}
              onClick={() => setCategoryFilter(cat.id)}
            >
              {cat.label}
            </Button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {STATUS_FILTERS.map((st) => (
            <Button
              key={st.id}
              type="button"
              size="xs"
              variant={statusFilter === st.id ? "secondary" : "ghost"}
              onClick={() => setStatusFilter(st.id)}
            >
              {st.label}
            </Button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
          No features match the selected category and state filters.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {filtered.map((feat) => (
            <div
              key={feat.id}
              className="flex min-w-0 flex-col justify-between rounded-xl border border-border bg-background p-4"
            >
              <div className="space-y-2">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    {feat.href && isRouteReady(feat.href) ? (
                      <Link
                        href={feat.href}
                        className="group inline-flex max-w-full items-center gap-1 truncate text-sm font-semibold text-foreground transition-colors hover:text-primary hover:underline"
                      >
                        <span className="truncate">{feat.name}</span>
                        <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground transition-colors group-hover:text-primary" />
                      </Link>
                    ) : (
                      <p className="truncate text-sm font-semibold text-foreground">
                        {feat.name}
                      </p>
                    )}
                    <p className="truncate text-xs text-muted-foreground">
                      {feat.category} · {feat.target_pr}
                    </p>
                  </div>
                  <FeatureStatusBadge status={feat.status} />
                </div>
                <p className="text-xs leading-relaxed text-muted-foreground">
                  {feat.summary}
                </p>
              </div>

              {feat.checks.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5 border-t border-border/60 pt-2.5">
                  {feat.checks.map((check) => (
                    <Badge
                      key={check}
                      variant="secondary"
                      className="h-auto max-w-full whitespace-normal break-all py-0.5 font-mono text-[10px] font-normal"
                    >
                      {check}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
