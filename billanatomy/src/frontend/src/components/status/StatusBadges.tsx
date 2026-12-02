import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type {
  FeatureOperationalState,
  InfraHealthState,
  ServiceOperationalState,
  VerticalOperationalState,
} from "@/types";

const EMERALD_BADGE =
  "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/50 dark:text-emerald-300";
const BLUE_BADGE =
  "border-blue-200 bg-blue-50 text-blue-700 dark:border-blue-900 dark:bg-blue-950/50 dark:text-blue-300";
const AMBER_BADGE =
  "border-amber-200 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/50 dark:text-amber-300";
const RED_BADGE =
  "border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300";
const MUTED_BADGE = "border-border bg-muted/60 text-muted-foreground";

const RESPONSIVE_BADGE_BASE = "max-w-full shrink-0";

export function InfraStatusBadge({
  status,
  className,
}: {
  status: InfraHealthState;
  className?: string;
}) {
  const map: Record<InfraHealthState, { label: string; className: string }> = {
    operational: { label: "Operational", className: EMERALD_BADGE },
    partial: { label: "Ready", className: BLUE_BADGE },
    degraded: { label: "Degraded", className: AMBER_BADGE },
    unconfigured: { label: "Setup Needed", className: AMBER_BADGE },
    unavailable: { label: "Offline", className: RED_BADGE },
  };
  const meta = map[status];
  return (
    <Badge
      variant="outline"
      className={cn(RESPONSIVE_BADGE_BASE, meta.className, className)}
    >
      {meta.label}
    </Badge>
  );
}

export function VerticalStatusBadge({
  status,
  className,
}: {
  status: VerticalOperationalState;
  className?: string;
}) {
  const map: Record<
    VerticalOperationalState,
    { label: string; className: string }
  > = {
    operational: { label: "Live", className: EMERALD_BADGE },
    catalog_ready: { label: "Catalog Active", className: BLUE_BADGE },
    planned: { label: "Planned", className: MUTED_BADGE },
    degraded: { label: "Degraded", className: RED_BADGE },
  };
  const meta = map[status];
  return (
    <Badge
      variant="outline"
      className={cn(RESPONSIVE_BADGE_BASE, meta.className, className)}
    >
      {meta.label}
    </Badge>
  );
}

export function ServiceStatusBadge({
  status,
  className,
}: {
  status: ServiceOperationalState;
  className?: string;
}) {
  const map: Record<
    ServiceOperationalState,
    { label: string; className: string }
  > = {
    operational: { label: "Live", className: EMERALD_BADGE },
    awaiting_sync: { label: "Ready", className: BLUE_BADGE },
    awaiting_parser: { label: "Active", className: AMBER_BADGE },
    coming_soon: { label: "Soon", className: MUTED_BADGE },
    degraded: { label: "Degraded", className: RED_BADGE },
  };
  const meta = map[status];
  return (
    <Badge
      variant="outline"
      className={cn(RESPONSIVE_BADGE_BASE, meta.className, className)}
    >
      {meta.label}
    </Badge>
  );
}

export function FeatureStatusBadge({
  status,
  className,
}: {
  status: FeatureOperationalState;
  className?: string;
}) {
  const map: Record<FeatureOperationalState, { label: string; className: string }> = {
    live: { label: "Live", className: EMERALD_BADGE },
    partial: { label: "In Progress", className: BLUE_BADGE },
    planned: { label: "Planned", className: MUTED_BADGE },
    degraded: { label: "Degraded", className: RED_BADGE },
  };
  const meta = map[status];
  return (
    <Badge
      variant="outline"
      className={cn(RESPONSIVE_BADGE_BASE, meta.className, className)}
    >
      {meta.label}
    </Badge>
  );
}
